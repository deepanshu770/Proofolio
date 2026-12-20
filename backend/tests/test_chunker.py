"""Unit tests for deterministic chunking strategies and helpers in app.services.chunker."""

from datetime import UTC, datetime

import pytest

from app.schemas.portfolio import (
    CandidatePortfolioSchema,
    EducationItem,
    ExperienceItem,
    LinksSchema,
    ProjectItem,
    SkillGroup,
)
from app.services.chunker import (
    CareerInsightChunkingStrategy,
    ChunkingStrategy,
    ChunkPayload,
    GitHubMarkdownChunkingStrategy,
    PdfPagesChunkingStrategy,
    ResumeChunkingStrategy,
    _parse_period_months,
    chunk_career_insight,
    chunk_github_markdown,
    chunk_pdf_pages,
    chunk_resume,
    estimate_tokens,
)
from app.services.parser import ParsedPage


def test_estimate_tokens_handles_empty_and_word_counts() -> None:
    """estimate_tokens returns 0 for blank text and ceil(words * 1.3) otherwise."""
    assert estimate_tokens("") == 0
    assert estimate_tokens("   \n\t  ") == 0
    assert estimate_tokens("hello") == 2
    assert estimate_tokens("one two three four") == 6
    assert estimate_tokens(" ".join(["token"] * 10)) == 13


def test_parse_period_months_handles_formats_and_edge_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_parse_period_months parses inclusive ranges, present keywords, and invalid inputs."""
    assert _parse_period_months("") is None
    assert _parse_period_months("No dates here") is None
    assert _parse_period_months("Jan 2022") is None
    assert _parse_period_months("Dec 2023 - Jan 2022") is None

    assert _parse_period_months("Jan 2022 – Nov 2022") == 11
    assert _parse_period_months("2020 - 2022") == 36
    assert _parse_period_months("2021 - 2021") == 12
    assert _parse_period_months("Sept 2021 - Jan 2022") == 5

    class _FixedDatetime:
        @staticmethod
        def now(_tz: object = None) -> datetime:
            return datetime(2025, 3, 15, tzinfo=UTC)

    monkeypatch.setattr("app.services.chunker.datetime", _FixedDatetime)
    assert _parse_period_months("Jan 2025 - Present") == 3
    assert _parse_period_months("2024 - Ongoing") == 15


def test_strategy_abc_hierarchy_and_payload_builder() -> None:
    """Concrete strategies inherit ChunkingStrategy and build clamped ChunkPayload items."""
    assert issubclass(ResumeChunkingStrategy, ChunkingStrategy)
    assert issubclass(CareerInsightChunkingStrategy, ChunkingStrategy)
    assert issubclass(GitHubMarkdownChunkingStrategy, ChunkingStrategy)
    assert issubclass(PdfPagesChunkingStrategy, ChunkingStrategy)

    with pytest.raises(TypeError):
        ChunkingStrategy()  # type: ignore[abstract]

    long_label = "  " + ("X" * 300) + "  "
    payload = ChunkingStrategy._build_payload(
        source_type="research_paper",
        section_label=long_label,
        content="alpha beta gamma",
        page_number=4,
    )
    assert isinstance(payload, ChunkPayload)
    assert len(payload.section_label) == 255
    assert payload.section_label == "X" * 255
    assert payload.page_number == 4
    assert payload.token_count == estimate_tokens("alpha beta gamma")
    assert payload.metadata_json == {}


def test_chunk_resume_builds_structured_entities_and_timeline() -> None:
    """chunk_resume emits summary, experience, project, and education chunks cleanly."""
    profile = CandidatePortfolioSchema(
        full_name="Ada Lovelace",
        headline="Principal Systems Architect",
        summary="Designs deterministic distributed engines.",
        location="London, UK",
        links=LinksSchema(
            github_url="https://github.com/ada",
            linkedin_url="https://linkedin.com/in/ada",
        ),
        skill_groups=[
            SkillGroup(domain="Backend", skills=["Python", "PostgreSQL"]),
            SkillGroup(domain="EmptyGroup", skills=[]),
        ],
        experience=[
            ExperienceItem(
                company="Analytical Engines",
                role="Staff Engineer",
                period="Jan 2022 - Dec 2022",
                location="Remote",
                highlights=["Cut tail latency by 40%"],
                technologies=["Python", "pgvector"],
            )
        ],
        projects=[
            ProjectItem(
                name="ProofFolio",
                tagline="Citation-grounded RAG portfolio",
                period="2024",
                repo_url="https://github.com/ada/prooffolio",
                live_url="https://prooffolio.dev",
                highlights=["Hybrid RRF retrieval"],
                technologies=["FastAPI", "Next.js"],
            )
        ],
        education=[
            EducationItem(
                institution="University of London",
                degree="BSc Computer Science",
                period="2017 - 2020",
                details=["First-class honours"],
            )
        ],
        publications_or_achievements=["Best Paper Award 2023"],
    )

    chunks = chunk_resume(profile)
    labels = [chunk.section_label for chunk in chunks]
    assert labels == [
        "Resume: Summary & Skills",
        "Resume: Experience - Analytical Engines (Staff Engineer)",
        "Resume: Project - ProofFolio",
        "Resume: Education",
    ]

    summary = chunks[0]
    assert summary.page_number is None
    assert summary.metadata_json == {"entity_type": "summary_skills"}
    assert "Location: London, UK" in summary.content
    assert "Total Listed Work Experience Duration (1 role): ~12 months (~1.0 years)" in summary.content
    assert "Links: github_url: https://github.com/ada" in summary.content
    assert "- Backend: Python, PostgreSQL" in summary.content
    assert "EmptyGroup" not in summary.content

    exp = chunks[1]
    assert exp.metadata_json == {
        "entity_type": "experience",
        "company": "Analytical Engines",
        "role": "Staff Engineer",
    }
    assert "Technologies: Python, pgvector" in exp.content

    proj = chunks[2]
    assert proj.metadata_json == {"entity_type": "project", "project_name": "ProofFolio"}
    assert "Repository: https://github.com/ada/prooffolio" in proj.content
    assert "Live URL: https://prooffolio.dev" in proj.content

    edu = chunks[3]
    assert edu.metadata_json == {"entity_type": "education"}
    assert "Best Paper Award 2023" in edu.content


def test_chunk_resume_omits_total_duration_when_period_unparseable_and_handles_fallback_pages() -> (
    None
):
    """Fallback page chunks capture only uncovered substantive resume lines."""
    profile = CandidatePortfolioSchema(
        full_name="Grace Hopper",
        headline="Compiler Pioneer",
        summary="Built COBOL and early linkers.",
        experience=[
            ExperienceItem(
                company="Eckert-Mauchly",
                role="Senior Mathematician",
                period="Early 1950s",
            )
        ],
    )
    pages = [
        ParsedPage(
            page_number=1,
            text=(
                "Grace Hopper\n"
                "Compiler Pioneer\n"
                "[REDACTED_DIRECTIVE]\n"
                "A B\n"
                "Patent US2930000 for automated symbolic tape compiler optimization\n"
            ),
        ),
        ParsedPage(
            page_number=2,
            text="Built COBOL and early linkers.",
        ),
    ]

    chunks = chunk_resume(profile, sanitized_pages=pages)
    assert chunks[0].page_number == 1
    assert "Work Experience Timeline:" in chunks[0].content
    assert "Total Listed Work Experience Duration" not in chunks[0].content
    assert not any(c.section_label == "Resume: Education" for c in chunks)

    fallback_chunks = [c for c in chunks if c.metadata_json.get("entity_type") == "fallback_page"]
    assert len(fallback_chunks) == 1
    assert fallback_chunks[0].page_number == 1
    assert fallback_chunks[0].section_label == "Resume: Page 1 (Additional)"
    assert "Patent US2930000" in fallback_chunks[0].content
    assert "[REDACTED_DIRECTIVE]" not in fallback_chunks[0].content


def test_chunk_resume_windows_long_fallback_pages() -> None:
    """ResumeChunkingStrategy windows large uncovered fallback text across chunks."""
    profile = CandidatePortfolioSchema(
        full_name="Linus Torvalds",
        headline="Kernel Maintainer",
        summary="Maintains Linux.",
    )
    long_uncovered = " ".join([f"subsystem{i}" for i in range(120)])
    pages = [ParsedPage(page_number=3, text=long_uncovered)]

    strategy = ResumeChunkingStrategy(fallback_max_tokens=40, fallback_overlap_tokens=10)
    chunks = strategy.chunk(profile, sanitized_pages=pages)
    fallback_chunks = [c for c in chunks if c.metadata_json.get("entity_type") == "fallback_page"]
    assert len(fallback_chunks) >= 3
    assert all(c.page_number == 3 for c in fallback_chunks)
    assert all(c.section_label == "Resume: Page 3 (Additional)" for c in fallback_chunks)


def test_chunk_career_insight_formats_qa_and_clamps_label() -> None:
    """chunk_career_insight emits a single self-contained chunk with clamped section label."""
    long_question = "How did you architect " + ("scalability " * 30)
    chunks = chunk_career_insight(
        category="architecture",
        question_prompt=long_question,
        answer_text="We partitioned workloads across shards.",
    )
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.source_type == "career_insight"
    assert chunk.page_number is None
    assert len(chunk.section_label) == 255
    assert chunk.section_label.startswith("Career Insight: How did you architect")
    assert chunk.metadata_json == {"category": "architecture"}
    assert "Category: architecture" in chunk.content
    assert "Answer: We partitioned workloads across shards." in chunk.content
    assert chunk.token_count == estimate_tokens(chunk.content)


def test_chunk_github_markdown_handles_empty_fences_headings_and_windowing() -> None:
    """GitHub chunker preserves nested fences, respects heading levels, and windows long sections."""
    assert chunk_github_markdown("org/repo", "README.md", "   \n  ") == []

    markdown = (
        "Preamble text.\n\n"
        "### Deep Dive\n"
        "```bash\n"
        "# Not a heading\n"
        "~~~\n"
        "# Still inside backtick fence\n"
        "~~~\n"
        "echo ok\n"
        "```\n\n"
        "## Long Section\n"
        + "\n\n".join(" ".join([f"word{i}_{j}" for j in range(30)]) for i in range(6))
    )
    strategy = GitHubMarkdownChunkingStrategy(max_tokens=80, overlap_tokens=20)
    chunks = strategy.chunk(
        repo="org/repo",
        file_path="docs/guide.md",
        markdown_text=markdown,
        source_url="https://github.com/org/repo/blob/main/docs/guide.md",
    )

    overview_chunks = [c for c in chunks if c.metadata_json["heading"] == "Overview"]
    assert len(overview_chunks) == 1
    assert overview_chunks[0].content == "Preamble text."
    assert overview_chunks[0].metadata_json["source_url"].endswith("docs/guide.md")

    deep_dive_chunks = [c for c in chunks if c.metadata_json["heading"] == "Deep Dive"]
    assert len(deep_dive_chunks) == 1
    assert "# Still inside backtick fence" in deep_dive_chunks[0].content
    assert "echo ok" in deep_dive_chunks[0].content

    long_chunks = [c for c in chunks if c.metadata_json["heading"] == "Long Section"]
    assert len(long_chunks) >= 3
    assert [c.metadata_json["part_index"] for c in long_chunks] == list(range(len(long_chunks)))


def test_chunk_github_markdown_keeps_oversized_fence_intact_and_omits_empty_source_url() -> None:
    """Oversized fenced code blocks are never split mid-fence and optional source_url is omitted."""
    huge_code_block = "```python\n" + "\n".join(f"x_{i} = {i}" for i in range(60)) + "\n```"
    markdown = f"# Code\nIntro paragraph.\n\n{huge_code_block}"

    strategy = GitHubMarkdownChunkingStrategy(max_tokens=40, overlap_tokens=10)
    chunks = strategy.chunk(
        repo="org/repo",
        file_path="CODE.md",
        markdown_text=markdown,
        source_url=None,
    )

    assert len(chunks) == 2
    assert "source_url" not in chunks[0].metadata_json
    assert chunks[1].content == huge_code_block


def test_chunk_pdf_pages_preserves_pages_skips_blanks_and_windows() -> None:
    """chunk_pdf_pages skips empty pages, splits headings, and enforces window limits."""
    pages = [
        ParsedPage(page_number=1, text="   \n  "),
        ParsedPage(
            page_number=2,
            text=(
                "# Abstract\n"
                + " ".join(f"abstract_{i}" for i in range(40))
                + "\n## Results\n"
                + " ".join(f"result_{i}" for i in range(60))
            ),
        ),
    ]
    strategy = PdfPagesChunkingStrategy(max_tokens=50, overlap_tokens=15)
    chunks = strategy.chunk("architecture_doc", "system-design.pdf", pages)

    assert len(chunks) >= 3
    assert all(c.source_type == "architecture_doc" for c in chunks)
    assert all(c.page_number == 2 for c in chunks)
    assert all(c.section_label == "system-design.pdf, p.2" for c in chunks)
    assert all(c.metadata_json == {"doc_title": "system-design.pdf"} for c in chunks)

    # Also exercise the top-level convenience function
    default_chunks = chunk_pdf_pages("research_paper", "paper.pdf", pages)
    assert len(default_chunks) == 2
    assert default_chunks[0].source_type == "research_paper"
    assert default_chunks[0].section_label == "paper.pdf, p.2"
