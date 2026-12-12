"""Facade exposing deterministic chunking strategies and convenience helpers."""

from datetime import UTC, datetime

from app.domain.models import ChunkPayload, ParsedPage
from app.schemas.portfolio import CandidatePortfolioSchema
from app.services.chunking.base import ChunkingStrategy, estimate_tokens
from app.services.chunking.strategies import (
    CareerInsightChunkingStrategy,
    GitHubMarkdownChunkingStrategy,
    PdfPagesChunkingStrategy,
    ResumeChunkingStrategy,
)
from app.services.chunking.timeline import parse_period_months

__all__ = [
    "CareerInsightChunkingStrategy",
    "ChunkPayload",
    "ChunkingStrategy",
    "GitHubMarkdownChunkingStrategy",
    "PdfPagesChunkingStrategy",
    "ResumeChunkingStrategy",
    "chunk_career_insight",
    "chunk_github_markdown",
    "chunk_pdf_pages",
    "chunk_resume",
    "estimate_tokens",
]


def _current_utc() -> datetime:
    """Return current UTC timestamp (resolves module-level `datetime` for test determinism)."""
    return datetime.now(UTC)


def _parse_period_months(period: str) -> int | None:
    """Compute inclusive month duration for an experience `period` string."""
    return parse_period_months(period, now_provider=_current_utc)


_DEFAULT_RESUME_STRATEGY = ResumeChunkingStrategy(now_provider=_current_utc)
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
