"""Regression tests for bounded chunk sizing, non-duplicating overlap, and PDF micro-section coalescing."""

from app.domain.models import ParsedPage
from app.schemas.portfolio import CandidatePortfolioSchema, ExperienceItem
from app.services.chat import _compact_chunk_text
from app.services.chunker import (
    GitHubMarkdownChunkingStrategy,
    PdfPagesChunkingStrategy,
    ResumeChunkingStrategy,
    estimate_tokens,
)
from app.services.chunking.text_utils import window_blocks


def test_window_blocks_avoids_duplicate_overlap_in_long_prose() -> None:
    """Long prose split across windows must not duplicate overlap sentences within a chunk."""
    paragraph = " ".join(
        f"Sentence {idx} covers hybrid retrieval latency and pgvector indexing."
        for idx in range(28)
    )
    chunks = window_blocks(paragraph, max_tokens=200, overlap_tokens=35)

    assert len(chunks) >= 3
    for chunk in chunks:
        assert estimate_tokens(chunk) <= 200
        for idx in range(28):
            assert chunk.count(f"Sentence {idx} ") <= 1


def test_default_chunk_limits_stay_bounded_with_small_overlap() -> None:
    """Default GitHub, PDF, and Resume chunkers use compact token caps and small overlaps."""
    gh = GitHubMarkdownChunkingStrategy()
    pdf = PdfPagesChunkingStrategy()
    res = ResumeChunkingStrategy()

    assert gh.max_tokens == 320
    assert gh.overlap_tokens == 40
    assert pdf.max_tokens == 280
    assert pdf.overlap_tokens == 35
    assert res.entity_max_tokens == 360
    assert res.entity_overlap_tokens == 35


def test_pdf_strategy_coalesces_tiny_title_sections_on_same_page() -> None:
    """Tiny leading title sections (<35 tokens) merge into the following section on the same page."""
    pages = [
        ParsedPage(
            page_number=1,
            text=(
                "# Research Note\n"
                "Aarav Mehta — Meridian Cloud Systems (2025)\n\n"
                "## Abstract\n"
                "Hybrid RAG combines dense vector search with lexical matching to preserve exact identifiers."
            ),
        )
    ]
    chunks = PdfPagesChunkingStrategy().chunk("research_paper", "paper.pdf", pages)

    assert len(chunks) == 1
    assert "Aarav Mehta" in chunks[0].content
    assert "Hybrid RAG combines dense vector search" in chunks[0].content


def test_resume_strategy_windows_oversized_entity_payloads() -> None:
    """Oversized resume entities are split cleanly using entity_max_tokens and entity_overlap_tokens."""
    highlights = [
        f"Engineered subsystem component {idx} reducing p99 latency across distributed shards."
        for idx in range(25)
    ]
    profile = CandidatePortfolioSchema(
        full_name="Ada Lovelace",
        headline="Principal Engineer",
        summary="Designs distributed systems.",
        experience=[
            ExperienceItem(
                company="Meridian",
                role="Staff Engineer",
                period="2020 - 2025",
                highlights=highlights,
            )
        ],
    )
    chunks = ResumeChunkingStrategy(entity_max_tokens=160, entity_overlap_tokens=25).chunk(profile)
    exp_chunks = [c for c in chunks if c.metadata_json.get("entity_type") == "experience"]

    assert len(exp_chunks) >= 2
    assert all(estimate_tokens(c.content) <= 160 for c in exp_chunks)


def test_compact_chunk_text_fits_full_default_chunks_without_truncation() -> None:
    """_compact_chunk_text preserves ~300-token chunks without chopping the tail."""
    oversized_chunk = " ".join(["pgvector"] * 220)
    bounded_chunk = " ".join(["Distributed retrieval latency."] * 35)  # ~1084 chars
    assert len(bounded_chunk) <= 1300
    assert _compact_chunk_text(bounded_chunk) == bounded_chunk
    assert _compact_chunk_text(oversized_chunk).endswith("…")
