"""Pure domain value objects shared across application services without ORM coupling."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID


@dataclass(frozen=True)
class ParsedPage:
    """Single parsed PDF page preserving 1-based page number, Markdown, and raw audit text."""

    page_number: int
    text: str
    raw_text: str = ""


@dataclass(frozen=True)
class ChunkPayload:
    """Normalized chunk ready for embedding and insertion into PostgreSQL."""

    source_type: str
    section_label: str
    page_number: int | None
    content: str
    token_count: int
    metadata_json: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievedChunk:
    """Single candidate evidence chunk ranked via Hybrid RAG RRF fusion."""

    chunk_id: UUID
    document_id: UUID
    source_type: str
    section_label: str
    page_number: int | None
    content: str
    source_url: str | None
    cosine_similarity: float
    lexical_rank: float
    rrf_score: float


@dataclass(frozen=True)
class GitHubMarkdownFile:
    """Single Markdown file retrieved from a GitHub repository."""

    path: str
    source_url: str
    content: str


@dataclass(frozen=True)
class GitHubRepoBundle:
    """Latest commit SHA and Markdown files for a GitHub repository."""

    repo: str
    commit_sha: str
    default_branch: str
    html_url: str
    files: list[GitHubMarkdownFile]


@dataclass(frozen=True)
class HealthCheckResult:
    """Aggregated readiness probe status across external infrastructure dependencies."""

    postgres_pgvector: bool
    redis: bool
    s3_bucket: bool

    @property
    def is_healthy(self) -> bool:
        """Return True only when all critical backing services are reachable."""
        return self.postgres_pgvector and self.redis and self.s3_bucket
