"""Concrete Strategy implementations for chunking candidate artifacts."""

import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.domain.models import ChunkPayload, ParsedPage
from app.schemas.portfolio import CandidatePortfolioSchema, ExperienceItem, ProjectItem
from app.services.chunking.base import ChunkingStrategy, estimate_tokens
from app.services.chunking.text_utils import (
    collect_overlap_blocks,
    split_atomic_blocks,
    split_markdown_sections,
    window_blocks,
)
from app.services.chunking.timeline import format_experience_timeline

_DEFAULT_GITHUB_MAX_TOKENS = 320
_DEFAULT_GITHUB_OVERLAP_TOKENS = 40
_DEFAULT_PDF_MAX_TOKENS = 280
_DEFAULT_PDF_OVERLAP_TOKENS = 35
_DEFAULT_RESUME_ENTITY_MAX_TOKENS = 360
_DEFAULT_RESUME_ENTITY_OVERLAP_TOKENS = 35
_MIN_PDF_SECTION_TOKENS = 35

_MIN_FALLBACK_WORD_LENGTH = 3
_FALLBACK_UNSEEN_WORD_RATIO = 0.45
_REDACTED_DIRECTIVE_MARKER = "[REDACTED_DIRECTIVE]"
_WORD_PATTERN = re.compile(r"[A-Za-z0-9+#.]+")


def _normalized_coverage_tokens(text: str) -> list[str]:
    """Normalize content words while retaining short uppercase and technical tokens."""
    tokens: list[str] = []
    for token in _WORD_PATTERN.findall(text):
        normalized = token.lower()
        if len(token) >= _MIN_FALLBACK_WORD_LENGTH:
            tokens.append(normalized)
        elif token.isupper() or normalized in {"go", "r", "c", "c++", "3.9"}:
            # Short uppercase/technical tokens are meaningful in resumes.
            tokens.append(normalized)
    return tokens


def _bigram_set(text: str) -> set[str]:
    """Build two-word phrases from normalized line text for similarity checks."""
    tokens = _normalized_coverage_tokens(text)
    return {f"{left} {right}" for left, right in zip(tokens, tokens[1:])}


def _extract_uncovered_page_lines(
    page_text: str,
    covered_words: set[str],
    min_unseen_ratio: float,
) -> list[str]:
    """Identify lines with substantial text not represented by existing chunk phrases."""
    uncovered_lines: list[str] = []

    # The caller may provide individual words or normalized full chunk text.
    # Build a phrase set from both representations for backward compatibility.
    covered_bigrams: set[str] = set()
    covered_lines: set[str] = set()
    for covered_entry in covered_words:
        normalized_entry = covered_entry.strip().lower()
        if normalized_entry:
            covered_lines.add(normalized_entry)
        covered_bigrams.update(_bigram_set(covered_entry))

    for line in page_text.splitlines():
        stripped_line = line.strip()
        if not stripped_line or stripped_line == _REDACTED_DIRECTIVE_MARKER:
            continue

        line_tokens = _normalized_coverage_tokens(stripped_line)
        if not line_tokens:
            continue

        line_bigrams = _bigram_set(stripped_line)
        if len(line_tokens) == 1:
            covered = line_tokens[0] in covered_lines
        else:
            matched_bigrams = len(line_bigrams & covered_bigrams)
            matching_ratio = matched_bigrams / max(1, len(line_bigrams))
            # Line-level similarity handles short phrases and repeated resume text.
            normalized_line = " ".join(line_tokens)
            line_is_covered = any(
                normalized_line in covered_line or covered_line in normalized_line
                for covered_line in covered_lines
                if len(covered_line) >= 8
            )
            covered = line_is_covered or matching_ratio >= 0.5

        if not covered:
            unseen_ratio = sum(token not in covered_lines for token in line_tokens) / len(line_tokens)
            if unseen_ratio >= min_unseen_ratio:
                uncovered_lines.append(stripped_line)

    return uncovered_lines


class ResumeChunkingStrategy(ChunkingStrategy):
    """Strategy 1: Build entity-level resume chunks plus fallback chunks for uncovered page text."""

    def __init__(
        self,
        *,
        fallback_max_tokens: int = _DEFAULT_PDF_MAX_TOKENS,
        fallback_overlap_tokens: int = _DEFAULT_PDF_OVERLAP_TOKENS,
        min_unseen_word_ratio: float = _FALLBACK_UNSEEN_WORD_RATIO,
        now_provider: Callable[[], datetime] | None = None,
        entity_max_tokens: int = _DEFAULT_RESUME_ENTITY_MAX_TOKENS,
        entity_overlap_tokens: int = _DEFAULT_RESUME_ENTITY_OVERLAP_TOKENS,
        max_tokens: int | None = None,
        overlap_tokens: int | None = None,
    ) -> None:
        # Optional generic limits make the strategy convenient in tests and callers.
        if max_tokens is not None:
            entity_max_tokens = max_tokens
        if overlap_tokens is not None:
            entity_overlap_tokens = overlap_tokens
        self.fallback_max_tokens = fallback_max_tokens
        self.fallback_overlap_tokens = fallback_overlap_tokens
        self.entity_max_tokens = entity_max_tokens
        self.entity_overlap_tokens = entity_overlap_tokens
        self.min_unseen_word_ratio = min_unseen_word_ratio
        self._now_provider = now_provider

    def chunk(
        self,
        profile: CandidatePortfolioSchema,
        sanitized_pages: list[ParsedPage] | None = None,
    ) -> list[ChunkPayload]:
        """Build structured summary, experience, project, education, and fallback resume chunks."""
        raw_entities: list[ChunkPayload] = []

        summary_chunk = self._build_summary_chunk(profile, has_pages=bool(sanitized_pages))
        if summary_chunk is not None:
            raw_entities.append(summary_chunk)

        raw_entities.extend(self._build_experience_chunks(profile.experience))
        raw_entities.extend(self._build_project_chunks(profile.projects))

        education_chunk = self._build_education_chunk(profile)
        if education_chunk is not None:
            raw_entities.append(education_chunk)

        chunks: list[ChunkPayload] = []
        for entity_payload in raw_entities:
            chunks.extend(self._window_resume_payload(entity_payload))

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

        timeline_summary = format_experience_timeline(
            profile.experience,
            now_provider=self._now_provider,
        )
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
            lines.extend(f"- {achievement}" for achievement in profile.publications_or_achievements)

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
            covered_line
            for chunk in existing_chunks
            for covered_line in chunk.content.splitlines()
            if covered_line.strip()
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
            windowed_parts = window_blocks(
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

    def _window_resume_payload(
        self,
        payload: ChunkPayload,
    ) -> list[ChunkPayload]:
        """Split an oversized resume entity while preserving its metadata and section label."""
        if estimate_tokens(payload.content) <= self.entity_max_tokens:
            return [payload]

        return [
            self._build_payload(
                source_type=payload.source_type,
                section_label=payload.section_label,
                page_number=payload.page_number,
                content=part,
                metadata=dict(payload.metadata_json),
            )
            for part in window_blocks(
                payload.content,
                max_tokens=self.entity_max_tokens,
                overlap_tokens=self.entity_overlap_tokens,
            )
        ]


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
            f"Category: {category}\nQuestion: {question_prompt}\nAnswer: {answer_text}"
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
        for heading, section_body in split_markdown_sections(markdown_text):
            section_label = f"GitHub: {repo}/{file_path} > {heading}"
            # Keep compact sections verbatim to preserve original intra-section formatting.
            if estimate_tokens(section_body) <= self.max_tokens:
                section_parts = [section_body]
            else:
                section_parts = window_blocks(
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


def _coalesce_micro_sections(
    sections: list[str],
    *,
    min_tokens: int,
    max_tokens: int,
) -> list[str]:
    """Merge tiny title/header sections with an adjacent section when they fit within `max_tokens`."""
    if len(sections) <= 1:
        return sections

    merged: list[str] = []
    pending = ""
    for section in sections:
        candidate = f"{pending}\n\n{section}".strip() if pending else section
        if estimate_tokens(candidate) < min_tokens:
            pending = candidate
            continue
        if pending and estimate_tokens(candidate) > max_tokens:
            merged.append(pending)
            pending = ""
            merged.append(section)
        else:
            merged.append(candidate)
            pending = ""

    if pending:
        if merged and estimate_tokens(f"{merged[-1]}\n\n{pending}") <= max_tokens:
            merged[-1] = f"{merged[-1]}\n\n{pending}"
        else:
            merged.append(pending)
    return merged


class PdfPagesChunkingStrategy(ChunkingStrategy):
    """Strategy 4: Build page-preserving PDF chunks (~280 tokens max, 35-token overlap)."""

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
            raw_sections = [
                section_body
                for _, section_body in split_markdown_sections(page.text)
                if section_body.strip()
            ]
            sections = _coalesce_micro_sections(
                raw_sections,
                min_tokens=min(_MIN_PDF_SECTION_TOKENS, self.max_tokens),
                max_tokens=self.max_tokens,
            )
            for section_body in sections:
                windowed_parts = window_blocks(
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
