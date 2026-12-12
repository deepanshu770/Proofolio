"""Concrete Strategy implementations for chunking candidate artifacts."""

import re
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.domain.models import ChunkPayload, ParsedPage
from app.schemas.portfolio import CandidatePortfolioSchema, ExperienceItem, ProjectItem
from app.services.chunking.base import ChunkingStrategy, estimate_tokens
from app.services.chunking.text_utils import split_markdown_sections, window_blocks
from app.services.chunking.timeline import format_experience_timeline

_DEFAULT_GITHUB_MAX_TOKENS = 600
_DEFAULT_GITHUB_OVERLAP_TOKENS = 100
_DEFAULT_PDF_MAX_TOKENS = 450
_DEFAULT_PDF_OVERLAP_TOKENS = 80

_MIN_FALLBACK_WORD_LENGTH = 3
_FALLBACK_UNSEEN_WORD_RATIO = 0.45
_REDACTED_DIRECTIVE_MARKER = "[REDACTED_DIRECTIVE]"
_WORD_PATTERN = re.compile(r"\w+")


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


class ResumeChunkingStrategy(ChunkingStrategy):
    """Strategy 1: Build entity-level resume chunks plus fallback chunks for uncovered page text."""

    def __init__(
        self,
        *,
        fallback_max_tokens: int = _DEFAULT_PDF_MAX_TOKENS,
        fallback_overlap_tokens: int = _DEFAULT_PDF_OVERLAP_TOKENS,
        min_unseen_word_ratio: float = _FALLBACK_UNSEEN_WORD_RATIO,
        now_provider: Callable[[], datetime] | None = None,
    ) -> None:
        self.fallback_max_tokens = fallback_max_tokens
        self.fallback_overlap_tokens = fallback_overlap_tokens
        self.min_unseen_word_ratio = min_unseen_word_ratio
        self._now_provider = now_provider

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
            for _, section_body in split_markdown_sections(page.text):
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
