"""Modular document ingestion pipelines package and backward-compatible facade."""

from contextlib import AbstractAsyncContextManager
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.s3_client import S3StorageService
from app.core.security import decrypt_token
from app.domain.models import GitHubRepoBundle
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncService
from app.services.ingestion.document_lifecycle import (
    assert_no_active_resume_parse,
    delete_document_and_cascade,
    delete_s3_objects_best_effort,
    persist_chunks_and_mark_indexed,
    queue_resume_document,
)
from app.services.ingestion.errors import (
    ResumeAlreadyParsingError,
)
from app.services.ingestion.errors import (
    format_ingestion_error_message as _format_ingestion_error_message,
)
from app.services.ingestion.insight_indexer import index_career_insight
from app.services.ingestion.pdf_processor import (
    download_parse_and_sanitize_pdf,
)
from app.services.ingestion.pdf_processor import (
    parse_pdf_with_ocr_fallback as _parse_pdf_with_ocr_fallback,
)
from app.services.ingestion.pdf_processor import (
    sanitize_pages as _sanitize_pages,
)
from app.services.ingestion.pipeline import (
    GitHubRepoIngestionPipeline as _BaseGitHubRepoIngestionPipeline,
)
from app.services.ingestion.pipeline import (
    IngestionPipeline,
    PreparedIngestionData,
)
from app.services.ingestion.pipeline import (
    IngestionPipelineFactory as _BaseIngestionPipelineFactory,
)
from app.services.ingestion.pipeline import (
    ResumeIngestionPipeline as _BaseResumeIngestionPipeline,
)
from app.services.ingestion.pipeline import (
    SupportingPdfIngestionPipeline as _BaseSupportingPdfIngestionPipeline,
)

__all__ = [
    "GitHubRepoIngestionPipeline",
    "IngestionPipeline",
    "IngestionPipelineFactory",
    "PreparedIngestionData",
    "ResumeAlreadyParsingError",
    "ResumeIngestionPipeline",
    "SupportingPdfIngestionPipeline",
    "_format_ingestion_error_message",
    "_parse_pdf_with_ocr_fallback",
    "_sanitize_pages",
    "assert_no_active_resume_parse",
    "delete_document_and_cascade",
    "delete_s3_objects_best_effort",
    "download_parse_and_sanitize_pdf",
    "index_career_insight",
    "ingest_github_repo_document",
    "ingest_pdf_document",
    "ingest_resume_document",
    "persist_chunks_and_mark_indexed",
    "queue_resume_document",
]


def _default_session_factory() -> AbstractAsyncContextManager[AsyncSession]:
    """Resolve `AsyncSessionLocal` via package namespace so test patches remain effective."""
    return AsyncSessionLocal()


def _default_decrypt_token(ciphertext: str) -> str:
    """Resolve `decrypt_token` via package namespace so test patches remain effective."""
    return decrypt_token(ciphertext)


class ResumeIngestionPipeline(_BaseResumeIngestionPipeline):
    """Resume ingestion pipeline bound by default to this package's session factory."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("session_factory", _default_session_factory)
        super().__init__(**kwargs)  # type: ignore[arg-type]


class SupportingPdfIngestionPipeline(_BaseSupportingPdfIngestionPipeline):
    """Supporting PDF ingestion pipeline bound by default to this package's session factory."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("session_factory", _default_session_factory)
        super().__init__(**kwargs)  # type: ignore[arg-type]


class GitHubRepoIngestionPipeline(_BaseGitHubRepoIngestionPipeline):
    """GitHub repo ingestion pipeline bound to this package's session and token helpers."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("session_factory", _default_session_factory)
        kwargs.setdefault("token_decryptor", _default_decrypt_token)
        super().__init__(**kwargs)  # type: ignore[arg-type]


class IngestionPipelineFactory(_BaseIngestionPipelineFactory):
    """Factory creating pipelines bound to this package's default session and token hooks."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("session_factory", _default_session_factory)
        kwargs.setdefault("token_decryptor", _default_decrypt_token)
        super().__init__(**kwargs)  # type: ignore[arg-type]

    def create_resume_pipeline(self, **kwargs: object) -> ResumeIngestionPipeline:
        return ResumeIngestionPipeline(session_factory=self._session_factory, **kwargs)  # type: ignore[arg-type]

    def create_supporting_pdf_pipeline(self, **kwargs: object) -> SupportingPdfIngestionPipeline:
        return SupportingPdfIngestionPipeline(session_factory=self._session_factory, **kwargs)  # type: ignore[arg-type]

    def create_github_repo_pipeline(self, **kwargs: object) -> GitHubRepoIngestionPipeline:
        return GitHubRepoIngestionPipeline(
            session_factory=self._session_factory,
            token_decryptor=self._token_decryptor,
            **kwargs,  # type: ignore[arg-type]
        )


async def ingest_resume_document(
    candidate_id: UUID,
    document_id: UUID,
    s3_key: str,
    content_type: str | None = None,
    filename: str | None = None,
    gemini_service: GeminiService | None = None,
    s3_service: S3StorageService | None = None,
    request_id: str | None = None,
) -> None:
    """Parse, sanitize, extract structured profile JSON, chunk, and embed a Resume PDF."""
    pipeline = ResumeIngestionPipeline(
        candidate_id=candidate_id,
        document_id=document_id,
        s3_key=s3_key,
        content_type=content_type,
        filename=filename,
        gemini_service=gemini_service,
        s3_service=s3_service,
        request_id=request_id,
    )
    await pipeline.run()


async def ingest_pdf_document(
    candidate_id: UUID,
    document_id: UUID,
    source_type: str,
    title: str,
    s3_key: str,
    content_type: str | None = None,
    filename: str | None = None,
    gemini_service: GeminiService | None = None,
    s3_service: S3StorageService | None = None,
    request_id: str | None = None,
) -> None:
    """Parse, sanitize, chunk (page-preserving), and embed a Research/Project/Arch PDF."""
    pipeline = SupportingPdfIngestionPipeline(
        candidate_id=candidate_id,
        document_id=document_id,
        source_type=source_type,
        title=title,
        s3_key=s3_key,
        content_type=content_type,
        filename=filename,
        gemini_service=gemini_service,
        s3_service=s3_service,
        request_id=request_id,
    )
    await pipeline.run()


async def ingest_github_repo_document(
    candidate_id: UUID,
    document_id: UUID,
    repo_full_name: str,
    encrypted_github_token: str,
    pre_fetched_bundle: GitHubRepoBundle | None = None,
    gemini_service: GeminiService | None = None,
    github_service: GitHubSyncService | None = None,
    request_id: str | None = None,
) -> None:
    """Fetch repo Markdown files, sanitize, chunk by headings, and embed into chunks."""
    pipeline = GitHubRepoIngestionPipeline(
        candidate_id=candidate_id,
        document_id=document_id,
        repo_full_name=repo_full_name,
        encrypted_github_token=encrypted_github_token,
        pre_fetched_bundle=pre_fetched_bundle,
        gemini_service=gemini_service,
        github_service=github_service,
        request_id=request_id,
    )
    await pipeline.run()
