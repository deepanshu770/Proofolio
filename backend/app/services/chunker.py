"""Deterministic chunking strategies for resumes, insights, GitHub docs, and PDFs."""

import math
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.schemas.portfolio import (
    CandidatePortfolioSchema,
    ExperienceItem,
    ProjectItem,
)
from app.services.parser import ParsedPage

# Conservative English-prose multiplier converting whitespace-delimited words to tokens.
_TOKENS_PER_WORD = 1.3
_MAX_SECTION_LABEL_LENGTH = 255
_MIN_SPLIT_WORDS = 20

_DEFAULT_GITHUB_MAX_TOKENS = 600
_DEFAULT_GITHUB_OVERLAP_TOKENS = 100
_DEFAULT_PDF_MAX_TOKENS = 450
_DEFAULT_PDF_OVERLAP_TOKENS = 80

_MIN_FALLBACK_WORD_LENGTH = 3
_FALLBACK_UNSEEN_WORD_RATIO = 0.45
_REDACTED_DIRECTIVE_MARKER = "[REDACTED_DIRECTIVE]"

_HEADING_PATTERN = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_CODE_FENCE_PATTERN = re.compile(r"^\s*(```|~~~)")
_WORD_PATTERN = re.compile(r"\w+")

_MONTH_NAME_TO_NUMBER = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
_DATE_TOKEN_PATTERN = re.compile(
    r"\b(?:(jan|january|feb|february|mar|march|apr|april|may|jun|june|"
    r"jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)\s+)?"
    r"(19\d{2}|20\d{2})\b",
    re.IGNORECASE,
)
_PRESENT_KEYWORD_PATTERN = re.compile(
    r"\b(?:present|current|now|till\s+date|ongoing)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ChunkPayload:
    """Normalized chunk ready for embedding and insertion into PostgreSQL."""

    source_type: str
    section_label: str
    page_number: int | None
    content: str
    token_count: int
    metadata_json: dict[str, Any] = field(default_factory=dict)


def estimate_tokens(text: str) -> int:
    """Estimate token count from whitespace-delimited words using a 1.3x multiplier."""
    words = text.split()
    if not words:
        return 0
    return max(1, math.ceil(len(words) * _TOKENS_PER_WORD))


def _truncate_label(label: str, limit: int = _MAX_SECTION_LABEL_LENGTH) -> str:
    """Strip whitespace and clamp a section label to the database column limit."""
    return label.strip()[:limit]


def _flush_lines(pending_lines: list[str], blocks: list[str]) -> None:
    """Join accumulated lines into a stripped block, append if non-empty, and clear buffer."""
    if not pending_lines:
        return
    joined_block = "\n".join(pending_lines).strip()
    if joined_block:
        blocks.append(joined_block)
    pending_lines.clear()


def _next_fence_marker(line: str, active_fence: str) -> str:
    """Track fenced code block state across lines so nested/comment `#` lines stay safe.

    Returns the opening fence marker (`` ``` `` or ``~~~``) when entering a fence, ``""``
    when a matching closing fence is encountered, or ``active_fence`` unchanged otherwise.
    """
    fence_match = _CODE_FENCE_PATTERN.match(line)
    if not fence_match:
        return active_fence
    if not active_fence:
        return fence_match.group(1)
    # Require the closing line to start with the same marker that opened the fence
    # so embedded alternate markers (e.g., ~~~ inside ```) do not close it prematurely.
    if line.strip().startswith(active_fence):
        return ""
    return active_fence


def _split_atomic_blocks(text: str) -> list[str]:
    """Split text into blank-line paragraphs while keeping fenced code blocks intact."""
    blocks: list[str] = []
    current_lines: list[str] = []
    active_fence = ""

    for line in text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)

        # Entering a code fence: flush preceding prose first so code stays an atomic block.
        if not active_fence and next_fence:
            _flush_lines(current_lines, blocks)
            current_lines.append(line)
            active_fence = next_fence
            continue

        # Leaving a code fence: append the closing marker before flushing the fenced block.
        if active_fence and not next_fence:
            current_lines.append(line)
            _flush_lines(current_lines, blocks)
            active_fence = ""
            continue

        if not active_fence and not line.strip():
            _flush_lines(current_lines, blocks)
        else:
            current_lines.append(line)

    _flush_lines(current_lines, blocks)
    return blocks


def _split_long_plain_block(
    block: str,
    max_tokens: int,
    overlap_tokens: int,
) -> list[str]:
    """Sub-split an oversized non-code block into overlapping word windows."""
    if estimate_tokens(block) <= max_tokens or _CODE_FENCE_PATTERN.match(block.lstrip()):
        return [block]

    words = block.split()
    # Floor max_words at 20 and cap overlap at half a window so step size always advances.
    max_words = max(_MIN_SPLIT_WORDS, int(max_tokens / _TOKENS_PER_WORD))
    overlap_words = min(max_words // 2, max(0, int(overlap_tokens / _TOKENS_PER_WORD)))
    step_words = max(1, max_words - overlap_words)

    windows: list[str] = []
    for start_index in range(0, len(words), step_words):
        end_index = start_index + max_words
        windows.append(" ".join(words[start_index:end_index]))
        # Stop once the window reaches the end so we do not emit a redundant trailing subset.
        if end_index >= len(words):
            break
    return windows


def _collect_overlap_blocks(
    chunk_blocks: list[str],
    overlap_tokens: int,
) -> tuple[list[str], int]:
    """Select trailing blocks from a completed chunk to carry over as context overlap."""
    if overlap_tokens <= 0:
        return [], 0

    selected_blocks: list[str] = []
    selected_tokens = 0
    for previous_block in reversed(chunk_blocks):
        previous_tokens = estimate_tokens(previous_block)
        if selected_blocks and selected_tokens + previous_tokens > overlap_tokens:
            break
        selected_blocks.append(previous_block)
        selected_tokens += previous_tokens
        if selected_tokens >= overlap_tokens:
            break

    selected_blocks.reverse()
    return selected_blocks, selected_tokens


def _window_blocks(text: str, max_tokens: int, overlap_tokens: int) -> list[str]:
    """Pack atomic blocks into chunks of at most `max_tokens` with trailing block overlap."""
    atomic_blocks = [
        part
        for block in _split_atomic_blocks(text)
        for part in _split_long_plain_block(block, max_tokens, overlap_tokens)
    ]
    if not atomic_blocks:
        return []

    chunks: list[str] = []
    current_blocks: list[str] = []
    current_tokens = 0

    for block in atomic_blocks:
        block_tokens = estimate_tokens(block)
        if current_blocks and current_tokens + block_tokens > max_tokens:
            chunks.append("\n\n".join(current_blocks))
            overlap_blocks, overlap_token_total = _collect_overlap_blocks(
                current_blocks,
                overlap_tokens,
            )
            # Only carry over overlap blocks if they still leave room for the incoming block.
            if overlap_token_total + block_tokens <= max_tokens:
                current_blocks, current_tokens = overlap_blocks, overlap_token_total
            else:
                current_blocks, current_tokens = [], 0

        current_blocks.append(block)
        current_tokens += block_tokens

    if current_blocks:
        chunks.append("\n\n".join(current_blocks))

    return chunks


def _split_markdown_sections(markdown_text: str) -> list[tuple[str, str]]:
    """Group Markdown lines into `(heading, body)` sections while keeping code fences intact."""
    raw_sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []
    active_fence = ""

    for line in markdown_text.splitlines():
        next_fence = _next_fence_marker(line, active_fence)
        if next_fence != active_fence or active_fence:
            active_fence = next_fence
            current_lines.append(line)
            continue

        heading_match = _HEADING_PATTERN.match(line)
        if heading_match:
            if any(item.strip() for item in current_lines):
                raw_sections.append((current_heading, current_lines))
            current_heading = heading_match.group(2).strip()
            current_lines = [line]
            continue

        current_lines.append(line)

    if any(item.strip() for item in current_lines):
        raw_sections.append((current_heading, current_lines))

    return [
        (heading, "\n".join(lines).strip())
        for heading, lines in raw_sections
        if any(item.strip() for item in lines)
    ]


def _parse_date_match_to_month_index(match: re.Match[str], default_month: int) -> int:
    """Convert a `(month?, year)` regex match into a linear month index (`year * 12 + month - 1`)."""
    month_token = (match.group(1) or "").lower()
    month_number = _MONTH_NAME_TO_NUMBER.get(month_token, default_month)
    year_number = int(match.group(2))
    return year_number * 12 + (month_number - 1)


def _parse_period_months(period: str) -> int | None:
    """Compute inclusive month duration for an experience `period` string when unambiguous."""
    if not period:
        return None

    date_matches = list(_DATE_TOKEN_PATTERN.finditer(period))
    if not date_matches:
        return None

    # Default year-only boundaries to Jan (start) and Dec (end) so '2020 - 2022' spans 36 months.
    start_month_index = _parse_date_match_to_month_index(date_matches[0], default_month=1)

    if len(date_matches) >= 2:
        end_month_index = _parse_date_match_to_month_index(date_matches[1], default_month=12)
    elif _PRESENT_KEYWORD_PATTERN.search(period):
        current_utc = datetime.now(UTC)
        end_month_index = current_utc.year * 12 + (current_utc.month - 1)
    else:
        return None

    if end_month_index < start_month_index:
        return None

    # Add 1 because employment date ranges are inclusive of both boundary months.
    return (end_month_index - start_month_index) + 1


def _format_experience_timeline(experience_items: list[ExperienceItem]) -> str:
    """Render a deterministic work-experience timeline and duration summary for RAG."""
    if not experience_items:
        return ""

    lines = ["Work Experience Timeline:"]
    total_months = 0
    parsed_all_durations = True

    for entry in experience_items:
        months = _parse_period_months(entry.period)
        if months is not None:
            total_months += months
            lines.append(
                f"- {entry.role} at {entry.company} ({entry.period}, ~{months} months)"
            )
        else:
            parsed_all_durations = False
            lines.append(f"- {entry.role} at {entry.company} ({entry.period})")

    if parsed_all_durations and total_months > 0:
        total_years = total_months / 12.0
        role_noun = "role" if len(experience_items) == 1 else "roles"
        lines.append(
            f"Total Listed Work Experience Duration ({len(experience_items)} {role_noun}): "
            f"~{total_months} months (~{total_years:.1f} years)"
        )
    return "\n".join(lines)


def _extract_uncovered_page_lines(
    page_text: str,
    covered_words: set[str],
    min_unseen_ratio: float,
) -> list[str]:
    """Identify raw resume lines containing sufficient unseen vocabulary not in entity chunks."""
    uncovered_lines: list[str] = []
    for line in page_text.splitlines():
        stripped_line = line.strip()
        if not stripped_line or stripped_line == _REDACTED_DIRECTIVE_MARKER:
            continue

        # Ignore 1-2 character tokens (bullets, prepositions) so coverage focuses on content words.
        line_words = [
            word.lower()
            for word in _WORD_PATTERN.findall(stripped_line)
            if len(word) >= _MIN_FALLBACK_WORD_LENGTH
        ]
        if not line_words:
            continue

        unseen_words = [word for word in line_words if word not in covered_words]
        if len(unseen_words) / len(line_words) >= min_unseen_ratio:
            uncovered_lines.append(stripped_line)

    return uncovered_lines


class ChunkingStrategy(ABC):
    """Abstract base strategy for turning parsed candidate artifacts into `ChunkPayload` items."""

    @abstractmethod
    def chunk(self, *args: Any, **kwargs: Any) -> list[ChunkPayload]:
        """Split a source artifact into normalized `ChunkPayload` instances."""

    @staticmethod
    def _build_payload(
        *,
        source_type: str,
        section_label: str,
        content: str,
        page_number: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> ChunkPayload:
        """Create a normalized `ChunkPayload` with clamped label and estimated token count."""
        return ChunkPayload(
            source_type=source_type,
            section_label=_truncate_label(section_label),
            page_number=page_number,
            content=content,
            token_count=estimate_tokens(content),
            metadata_json=metadata or {},
        )


class ResumeChunkingStrategy(ChunkingStrategy):
    """Strategy 1: Build entity-level resume chunks plus fallback chunks for uncovered page text."""

    def __init__(
        self,
        *,
        fallback_max_tokens: int = _DEFAULT_PDF_MAX_TOKENS,
        fallback_overlap_tokens: int = _DEFAULT_PDF_OVERLAP_TOKENS,
        min_unseen_word_ratio: float = _FALLBACK_UNSEEN_WORD_RATIO,
    ) -> None:
        self.fallback_max_tokens = fallback_max_tokens
        self.fallback_overlap_tokens = fallback_overlap_tokens
        self.min_unseen_word_ratio = min_unseen_word_ratio

    def chunk(
        self,
        profile: CandidatePortfolioSchema,
        sanitized_pages: list[ParsedPage] | None = None,
    ) -> list[ChunkPayload]:
        """Build structured summary, experience, project, education, and fallback resume chunks."""
        chunks: list[ChunkPayload] = []

        summary_chunk = self._build_summary_chunk(profile, has_pages=bool(sanitized_pages))
        if summary_chunk is not None:
            chunks.append(summary_chunk)

        chunks.extend(self._build_experience_chunks(profile.experience))
        chunks.extend(self._build_project_chunks(profile.projects))

        education_chunk = self._build_education_chunk(profile)
        if education_chunk is not None:
            chunks.append(education_chunk)

        if sanitized_pages:
            chunks.extend(self._build_fallback_page_chunks(sanitized_pages, chunks))

        return chunks

    def _build_summary_chunk(
        self,
        profile: CandidatePortfolioSchema,
        *,
        has_pages: bool,
    ) -> ChunkPayload | None:
        """Build the top-level Summary & Skills chunk from extracted portfolio metadata."""
        sections: list[str] = [
            f"Name: {profile.full_name}",
            f"Headline: {profile.headline}",
        ]
        if profile.location:
            sections.append(f"Location: {profile.location}")
        if profile.summary:
            sections.append(f"Summary: {profile.summary}")

        timeline_summary = _format_experience_timeline(profile.experience)
        if timeline_summary:
            sections.append(timeline_summary)

        link_entries = [
            f"{link_name}: {link_url}"
            for link_name, link_url in profile.links.model_dump(exclude_none=True).items()
            if link_url
        ]
        if link_entries:
            sections.append("Links: " + ", ".join(link_entries))

        skill_lines = [
            f"- {skill_group.domain}: {', '.join(skill_group.skills)}"
            for skill_group in profile.skill_groups
            if skill_group.skills
        ]
        if skill_lines:
            sections.append("Skills:\n" + "\n".join(skill_lines))

        summary_text = "\n".join(sections).strip()
        if not summary_text:
            return None

        return self._build_payload(
            source_type="resume",
            section_label="Resume: Summary & Skills",
            page_number=1 if has_pages else None,
            content=summary_text,
            metadata={"entity_type": "summary_skills"},
        )

    def _build_experience_chunks(
        self,
        experience_items: list[ExperienceItem],
    ) -> list[ChunkPayload]:
        """Build one self-contained chunk per work experience entry."""
        chunks: list[ChunkPayload] = []
        for entry in experience_items:
            lines = [
                f"Company: {entry.company}",
                f"Role: {entry.role}",
                f"Period: {entry.period}",
            ]
            if entry.location:
                lines.append(f"Location: {entry.location}")
            if entry.highlights:
                lines.append(
                    "Highlights:\n" + "\n".join(f"- {highlight}" for highlight in entry.highlights)
                )
            if entry.technologies:
                lines.append("Technologies: " + ", ".join(entry.technologies))

            chunks.append(
                self._build_payload(
                    source_type="resume",
                    section_label=f"Resume: Experience - {entry.company} ({entry.role})",
                    content="\n".join(lines),
                    metadata={
                        "entity_type": "experience",
                        "company": entry.company,
                        "role": entry.role,
                    },
                )
            )
        return chunks

    def _build_project_chunks(self, projects: list[ProjectItem]) -> list[ChunkPayload]:
        """Build one self-contained chunk per listed engineering project."""
        chunks: list[ChunkPayload] = []
        for project in projects:
            lines = [
                f"Project: {project.name}",
                f"Tagline: {project.tagline}",
            ]
            if project.period:
                lines.append(f"Period: {project.period}")
            if project.repo_url:
                lines.append(f"Repository: {project.repo_url}")
            if project.live_url:
                lines.append(f"Live URL: {project.live_url}")
            if project.highlights:
                lines.append(
                    "Highlights:\n"
                    + "\n".join(f"- {highlight}" for highlight in project.highlights)
                )
            if project.technologies:
                lines.append("Technologies: " + ", ".join(project.technologies))

            chunks.append(
                self._build_payload(
                    source_type="resume",
                    section_label=f"Resume: Project - {project.name}",
                    content="\n".join(lines),
                    metadata={"entity_type": "project", "project_name": project.name},
                )
            )
        return chunks

    def _build_education_chunk(
        self,
        profile: CandidatePortfolioSchema,
    ) -> ChunkPayload | None:
        """Build a single Education & Achievements chunk when entries exist."""
        lines: list[str] = []
        for education_item in profile.education:
            lines.append(
                f"{education_item.degree} — {education_item.institution} ({education_item.period})"
            )
            lines.extend(f"- {detail}" for detail in education_item.details)

        if profile.publications_or_achievements:
            lines.append("Publications & Achievements:")
            lines.extend(
                f"- {achievement}" for achievement in profile.publications_or_achievements
            )

        if not lines:
            return None

        return self._build_payload(
            source_type="resume",
            section_label="Resume: Education",
            content="\n".join(lines),
            metadata={"entity_type": "education"},
        )

    def _build_fallback_page_chunks(
        self,
        sanitized_pages: list[ParsedPage],
        existing_chunks: list[ChunkPayload],
    ) -> list[ChunkPayload]:
        """Capture resume page lines not already covered by structured entity chunks."""
        covered_words = {
            word.lower()
            for chunk in existing_chunks
            for word in _WORD_PATTERN.findall(chunk.content)
        }
        fallback_chunks: list[ChunkPayload] = []

        for page in sanitized_pages:
            uncovered_lines = _extract_uncovered_page_lines(
                page.text,
                covered_words,
                self.min_unseen_word_ratio,
            )
            if not uncovered_lines:
                continue

            fallback_text = "\n".join(uncovered_lines)
            windowed_parts = _window_blocks(
                fallback_text,
                max_tokens=self.fallback_max_tokens,
                overlap_tokens=self.fallback_overlap_tokens,
            )
            for part in windowed_parts:
                fallback_chunks.append(
                    self._build_payload(
                        source_type="resume",
                        section_label=f"Resume: Page {page.page_number} (Additional)",
                        page_number=page.page_number,
                        content=part,
                        metadata={"entity_type": "fallback_page"},
                    )
                )

        return fallback_chunks


class CareerInsightChunkingStrategy(ChunkingStrategy):
    """Strategy 2: Build a single self-contained chunk for a candidate Career Insight."""

    def chunk(
        self,
        category: str,
        question_prompt: str,
        answer_text: str,
    ) -> list[ChunkPayload]:
        """Format a Career Insight Q&A pair as one retrieval chunk."""
        content = (
            f"Category: {category}\n"
            f"Question: {question_prompt}\n"
            f"Answer: {answer_text}"
        ).strip()
        return [
            self._build_payload(
                source_type="career_insight",
                section_label=f"Career Insight: {question_prompt}",
                content=content,
                metadata={"category": category},
            )
        ]


class GitHubMarkdownChunkingStrategy(ChunkingStrategy):
    """Strategy 3: Split Markdown by headings (`#`, `##`, `###`) keeping code fences intact."""

    def __init__(
        self,
        *,
        max_tokens: int = _DEFAULT_GITHUB_MAX_TOKENS,
        overlap_tokens: int = _DEFAULT_GITHUB_OVERLAP_TOKENS,
    ) -> None:
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens

    def chunk(
        self,
        repo: str,
        file_path: str,
        markdown_text: str,
        source_url: str | None = None,
    ) -> list[ChunkPayload]:
        """Split a repository Markdown file into heading-scoped, fence-safe chunks."""
        if not markdown_text.strip():
            return []

        chunks: list[ChunkPayload] = []
        for heading, section_body in _split_markdown_sections(markdown_text):
            section_label = f"GitHub: {repo}/{file_path} > {heading}"
            # Keep compact sections verbatim to preserve original intra-section formatting.
            if estimate_tokens(section_body) <= self.max_tokens:
                section_parts = [section_body]
            else:
                section_parts = _window_blocks(
                    section_body,
                    max_tokens=self.max_tokens,
                    overlap_tokens=self.overlap_tokens,
                )

            for part_index, part in enumerate(section_parts):
                metadata: dict[str, Any] = {
                    "repo": repo,
                    "file_path": file_path,
                    "heading": heading,
                    "part_index": part_index,
                }
                if source_url:
                    metadata["source_url"] = source_url

                chunks.append(
                    self._build_payload(
                        source_type="github_markdown",
                        section_label=section_label,
                        content=part,
                        metadata=metadata,
                    )
                )

        return chunks


class PdfPagesChunkingStrategy(ChunkingStrategy):
    """Strategy 4: Build page-preserving PDF chunks (~450 tokens max, 80-token overlap)."""

    def __init__(
        self,
        *,
        max_tokens: int = _DEFAULT_PDF_MAX_TOKENS,
        overlap_tokens: int = _DEFAULT_PDF_OVERLAP_TOKENS,
    ) -> None:
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens

    def chunk(
        self,
        source_type: str,
        doc_title: str,
        pages: list[ParsedPage],
    ) -> list[ChunkPayload]:
        """Split each non-empty PDF page at heading boundaries and window within token limits."""
        chunks: list[ChunkPayload] = []

        for page in pages:
            if not page.text.strip():
                continue

            section_label = f"{doc_title}, p.{page.page_number}"
            for _, section_body in _split_markdown_sections(page.text):
                windowed_parts = _window_blocks(
                    section_body,
                    max_tokens=self.max_tokens,
                    overlap_tokens=self.overlap_tokens,
                )
                for part in windowed_parts:
                    chunks.append(
                        self._build_payload(
                            source_type=source_type,
                            section_label=section_label,
                            page_number=page.page_number,
                            content=part,
                            metadata={"doc_title": doc_title},
                        )
                    )

        return chunks


_DEFAULT_RESUME_STRATEGY = ResumeChunkingStrategy()
_DEFAULT_CAREER_INSIGHT_STRATEGY = CareerInsightChunkingStrategy()
_DEFAULT_GITHUB_MARKDOWN_STRATEGY = GitHubMarkdownChunkingStrategy()
_DEFAULT_PDF_PAGES_STRATEGY = PdfPagesChunkingStrategy()


def chunk_resume(
    profile: CandidatePortfolioSchema,
    sanitized_pages: list[ParsedPage] | None = None,
) -> list[ChunkPayload]:
    """Strategy 1: Build entity-level resume chunks plus fallback raw page chunks."""
    return _DEFAULT_RESUME_STRATEGY.chunk(profile, sanitized_pages=sanitized_pages)


def chunk_career_insight(
    category: str,
    question_prompt: str,
    answer_text: str,
) -> list[ChunkPayload]:
    """Strategy 2: Build a single self-contained chunk for a Career Insight."""
    return _DEFAULT_CAREER_INSIGHT_STRATEGY.chunk(
        category=category,
        question_prompt=question_prompt,
        answer_text=answer_text,
    )


def chunk_github_markdown(
    repo: str,
    file_path: str,
    markdown_text: str,
    source_url: str | None = None,
) -> list[ChunkPayload]:
    """Strategy 3: Split Markdown by headings (`#`, `##`, `###`) keeping code fences intact."""
    return _DEFAULT_GITHUB_MARKDOWN_STRATEGY.chunk(
        repo=repo,
        file_path=file_path,
        markdown_text=markdown_text,
        source_url=source_url,
    )


def chunk_pdf_pages(
    source_type: str,
    doc_title: str,
    pages: list[ParsedPage],
) -> list[ChunkPayload]:
    """Strategy 4: Build page-preserving PDF chunks (~450 tokens max, 80-token overlap)."""
    return _DEFAULT_PDF_PAGES_STRATEGY.chunk(
        source_type=source_type,
        doc_title=doc_title,
        pages=pages,
    )
