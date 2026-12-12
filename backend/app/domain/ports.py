"""Segregated Protocol interfaces (Ports) enforcing ISP and Dependency Inversion."""

from collections.abc import AsyncIterator
from typing import Any, Protocol, runtime_checkable
from uuid import UUID

from app.domain.models import GitHubRepoBundle, RetrievedChunk
from app.schemas.candidate import GitHubRepoItem
from app.schemas.jd import JDFitResponse, JDRequirementsExtraction
from app.schemas.portfolio import CandidatePortfolioSchema
from app.schemas.public import ChatScope


@runtime_checkable
class ObjectStoragePort(Protocol):
    """Port for object storage operations (upload, download, delete, presign, health)."""

    async def check_bucket_access(self) -> bool:
        """Verify that the target storage bucket exists and is reachable."""
        ...

    async def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/pdf",
    ) -> str:
        """Upload raw bytes under `key` and return the persisted object key."""
        ...

    async def download_bytes(self, key: str) -> bytes:
        """Download and return the full byte payload for `key`."""
        ...

    async def delete_object(self, key: str) -> None:
        """Delete the object stored at `key`."""
        ...

    def generate_presigned_download_url(self, key: str, expires_in: int = 900) -> str:
        """Generate a time-limited presigned GET URL for browser download."""
        ...


@runtime_checkable
class EmbeddingPort(Protocol):
    """Segregated port for generating text and query embedding vectors."""

    async def embed_texts(self, items: list[tuple[str, str]]) -> list[list[float]]:
        """Embed `(title, text)` pairs into fixed-dimension vectors."""
        ...

    async def embed_query(self, query: str) -> list[float]:
        """Embed a search query string into a fixed-dimension vector."""
        ...


@runtime_checkable
class ResumeExtractorPort(Protocol):
    """Segregated port for extracting structured portfolio JSON from resume Markdown."""

    async def extract_resume_schema(self, markdown_text: str) -> CandidatePortfolioSchema:
        """Parse sanitized resume Markdown into a validated `CandidatePortfolioSchema`."""
        ...


@runtime_checkable
class PdfOcrPort(Protocol):
    """Segregated port for transcribing scanned PDF page images into Markdown."""

    async def ocr_pdf_page_images(
        self, page_images: list[tuple[int, bytes]]
    ) -> list[tuple[int, str]]:
        """Transcribe `(page_number, png_bytes)` pairs into `(page_number, markdown)`."""
        ...


@runtime_checkable
class ChatStreamerPort(Protocol):
    """Segregated port for streaming grounded recruiter chat tokens."""

    def stream_grounded_chat(
        self,
        system_prompt: str,
        user_prompt: str,
    ) -> AsyncIterator[str]:
        """Yield incremental text deltas for a grounded chat response."""
        ...


@runtime_checkable
class JDSynthesizerPort(Protocol):
    """Segregated port for JD requirement extraction and fit matrix synthesis."""

    async def extract_jd_requirements(self, job_description: str) -> JDRequirementsExtraction:
        """Extract role title and prioritized requirements from raw JD text."""
        ...

    async def synthesize_jd_fit(
        self,
        system_prompt: str,
        evidence_prompt: str,
    ) -> JDFitResponse:
        """Synthesize a citation-grounded JD Fit & Gap Matrix response."""
        ...


@runtime_checkable
class GitHubProviderPort(Protocol):
    """Port abstracting GitHub repository discovery and Markdown bundle retrieval."""

    async def list_repos(self, access_token: str) -> list[GitHubRepoItem]:
        """List repositories accessible to the authenticated candidate."""
        ...

    async def get_repo_head(
        self,
        access_token: str,
        repo_full_name: str,
    ) -> tuple[str, str, str]:
        """Return `(default_branch, html_url, latest_commit_sha)` for `repo_full_name`."""
        ...

    async def fetch_repo_markdown_bundle(
        self,
        access_token: str,
        repo_full_name: str,
    ) -> GitHubRepoBundle:
        """Fetch latest commit SHA and target Markdown files for `repo_full_name`."""
        ...


@runtime_checkable
class CachePort(Protocol):
    """Port for fail-open JSON caching keyed by versioned string identifiers."""

    async def get_json(self, key: str) -> Any | None:
        """Retrieve and decode a cached JSON value, returning None on miss or error."""
        ...

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        """Serialize and store a JSON value with an expiration TTL."""
        ...


@runtime_checkable
class RetrieverPort(Protocol):
    """Port for tenant-isolated Hybrid RAG chunk retrieval."""

    async def retrieve(
        self,
        candidate_id: UUID,
        query: str,
        *,
        scope: ChatScope = "all",
        top_k: int = 8,
        refusal_reason_out: list[str] | None = None,
        allow_holistic_expansion: bool = False,
    ) -> list[RetrievedChunk]:
        """Retrieve ranked evidence chunks scoped to `candidate_id`."""
        ...


@runtime_checkable
class TextSanitizerPort(Protocol):
    """Port for prompt-injection sanitization of untrusted text."""

    def sanitize(
        self,
        raw_text: str,
        source_type: str = "unknown",
    ) -> tuple[str, list[dict[str, Any]]]:
        """Return `(cleaned_text, anomaly_flags)`."""
        ...
