"""Modular chunking strategies package."""

from app.domain.models import ChunkPayload
from app.services.chunking.base import ChunkingStrategy, estimate_tokens
from app.services.chunking.strategies import (
    CareerInsightChunkingStrategy,
    GitHubMarkdownChunkingStrategy,
    PdfPagesChunkingStrategy,
    ResumeChunkingStrategy,
)
from app.services.chunking.timeline import format_experience_timeline, parse_period_months

__all__ = [
    "CareerInsightChunkingStrategy",
    "ChunkPayload",
    "ChunkingStrategy",
    "GitHubMarkdownChunkingStrategy",
    "PdfPagesChunkingStrategy",
    "ResumeChunkingStrategy",
    "estimate_tokens",
    "format_experience_timeline",
    "parse_period_months",
]
