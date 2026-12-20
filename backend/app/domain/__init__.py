"""Pure domain layer containing segregated port interfaces and value objects."""

from app.domain.models import (
    ChunkPayload,
    GitHubMarkdownFile,
    GitHubRepoBundle,
    HealthCheckResult,
    ParsedPage,
    RetrievedChunk,
)
from app.domain.ports import (
    CachePort,
    ChatStreamerPort,
    EmbeddingPort,
    GitHubProviderPort,
    JDSynthesizerPort,
    ObjectStoragePort,
    PdfOcrPort,
    ResumeExtractorPort,
    RetrieverPort,
    TextSanitizerPort,
)

__all__ = [
    "CachePort",
    "ChatStreamerPort",
    "ChunkPayload",
    "EmbeddingPort",
    "GitHubMarkdownFile",
    "GitHubProviderPort",
    "GitHubRepoBundle",
    "HealthCheckResult",
    "JDSynthesizerPort",
    "ObjectStoragePort",
    "ParsedPage",
    "PdfOcrPort",
    "ResumeExtractorPort",
    "RetrievedChunk",
    "RetrieverPort",
    "TextSanitizerPort",
]
