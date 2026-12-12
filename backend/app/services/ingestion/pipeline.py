"""Template Method ingestion pipelines and factory for resumes, PDFs, and GitHub repos."""

import asyncio
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.logging import bind_request_context, clear_request_context, get_logger
from app.core.s3_client import S3StorageService
from app.core.security import decrypt_token
from app.core.tracing import get_tracer
from app.domain.models import ChunkPayload, GitHubRepoBundle
from app.domain.ports import (
    EmbeddingPort,
    GitHubProviderPort,
    ObjectStoragePort,
    PdfOcrPort,
    ResumeExtractorPort,
)
from app.models.document import Document
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.document_repo import DocumentRepository
from app.schemas.portfolio import CandidatePortfolioSchema
from app.services.chunker import chunk_github_markdown, chunk_pdf_pages, chunk_resume
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncService
from app.services.ingestion.document_lifecycle import (
    delete_s3_objects_best_effort,
    persist_chunks_and_mark_indexed,
)
from app.services.ingestion.errors import (
    EXPECTED_INGESTION_ERRORS,
    MAX_ERROR_MESSAGE_LENGTH,
    format_ingestion_error_message,
)
from app.services.ingestion.pdf_processor import download_parse_and_sanitize_pdf
from app.services.sanitizer import sanitize_text

logger = get_logger(__name__)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


@dataclass(frozen=True)
class PreparedIngestionData:
    """Chunk payloads and audit metadata produced before embedding and DB persistence."""

    chunk_payloads: list[ChunkPayload]
    injection_flags: list[dict[str, Any]] = field(default_factory=list)
    extracted_profile: CandidatePortfolioSchema | None = None
    repo_bundle: GitHubRepoBundle | None = None


class IngestionPipeline(ABC):
    """Template Method base class orchestrating tracked background document ingestion."""

    def __init__(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        source_type: str,
        gemini_service: EmbeddingPort | None = None,
        request_id: str | None = None,
        session_factory: SessionFactory | None = None,
    ) -> None:
        self.candidate_id = candidate_id
        self.document_id = document_id
        self.source_type = source_type
        self.gemini: Any = gemini_service or GeminiService()
        self.request_id = request_id
        self._session_factory = session_factory or AsyncSessionLocal

    def _open_session(self) -> AbstractAsyncContextManager[AsyncSession]:
        """Open a scoped async DB session via the configured session factory."""
        return self._session_factory()

    async def _mark_document_parsing(self) -> None:
        """Transition the target document to `'parsing'` so progress is visible early."""
        async with self._open_session() as session:
            document = await DocumentRepository(session).get_for_candidate(
                self.candidate_id,
                self.document_id,
            )
            document.status = "parsing"
            await session.commit()

    async def _mark_document_failed(self, error_message: str) -> None:
        """Persist `'failed'` status and truncated error details in an isolated session."""
        try:
            async with self._open_session() as session:
                document = await DocumentRepository(session).get_for_candidate_optional(
                    self.candidate_id,
                    self.document_id,
                )
                if document is not None:
                    document.status = "failed"
                    document.error_message = error_message[:MAX_ERROR_MESSAGE_LENGTH]
                    await session.commit()
        except SQLAlchemyError:
            logger.exception(
                "ingestion_mark_failed_db_error",
                candidate_id=str(self.candidate_id),
                document_id=str(self.document_id),
            )

    async def run(self) -> None:
        """Execute the full tracked ingestion lifecycle with error capture and tracing."""
        start_time = time.perf_counter()
        bind_request_context(request_id=self.request_id, candidate_id=str(self.candidate_id))
        tracer = get_tracer()

        try:
            with tracer.trace_request(
                "ingest-document",
                as_type="chain",
                user_id=str(self.candidate_id),
                tags=["feature:ingestion", f"source:{self.source_type}"],
                input_data=self._build_trace_input(),
                metadata={
                    "request_id": self.request_id,
                    "document_id": str(self.document_id),
                    "source_type": self.source_type,
                },
            ) as trace:
                chunk_count, flag_count = await self._execute_steps()
                duration_ms = round(max(0.0, time.perf_counter() - start_time) * 1000, 2)
                trace.update(
                    output={
                        "status": "indexed",
                        "chunk_count": chunk_count,
                        "injection_flag_count": flag_count,
                    },
                    metadata={"document_id": str(self.document_id), "duration_ms": duration_ms},
                )
                logger.info(
                    "ingestion_job_completed",
                    source_type=self.source_type,
                    document_id=str(self.document_id),
                    chunk_count=chunk_count,
                    injection_flag_count=flag_count,
                    duration_ms=duration_ms,
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Always transition the document to 'failed' so unexpected crashes never leave
            # a document stuck indefinitely in 'parsing'.
            if isinstance(exc, _EXPECTED_WITH_OCR_ERRORS()):
                logger.error(
                    "ingestion_job_failed",
                    source_type=self.source_type,
                    document_id=str(self.document_id),
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
            else:
                logger.exception(
                    "ingestion_job_unexpected_error",
                    source_type=self.source_type,
                    document_id=str(self.document_id),
                    error_type=type(exc).__name__,
                )
            await self._mark_document_failed(format_ingestion_error_message(exc))
        finally:
            tracer.flush()
            clear_request_context()

    async def _execute_steps(self) -> tuple[int, int]:
        """Run the fixed ingestion template: mark parsing, prepare, embed, persist, cleanup."""
        await self._mark_document_parsing()
        prepared = await self._prepare_chunks()
        if not prepared.chunk_payloads:
            raise ValueError(f"Document ({self.source_type}) produced zero indexable chunks.")

        embedding_vectors = await self.gemini.embed_texts(
            [(chunk.section_label, chunk.content) for chunk in prepared.chunk_payloads]
        )
        await self._persist_results(prepared, embedding_vectors)
        return len(prepared.chunk_payloads), len(prepared.injection_flags)

    @abstractmethod
    def _build_trace_input(self) -> dict[str, Any]:
        """Return sanitized input metadata attached to the observability trace."""

    @abstractmethod
    async def _prepare_chunks(self) -> PreparedIngestionData:
        """Fetch, sanitize, and chunk the source document into `PreparedIngestionData`."""

    async def _persist_results(
        self,
        prepared: PreparedIngestionData,
        embedding_vectors: list[list[float]],
    ) -> None:
        """Persist embedded chunks, run transaction hooks, and mark the document `'indexed'`."""
        self._validate_prepared_data(prepared)

        async with self._open_session() as session:
            stale_s3_keys = await self._prepare_transaction(session, prepared)
            document = await DocumentRepository(session).get_for_candidate(
                self.candidate_id,
                self.document_id,
            )
            self._apply_document_metadata(document, prepared)
            await persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=self.candidate_id,
                document=document,
                chunk_payloads=prepared.chunk_payloads,
                embedding_vectors=embedding_vectors,
                injection_flags=prepared.injection_flags,
            )
            await session.commit()

        await self._after_persist_commit(stale_s3_keys)

    def _validate_prepared_data(self, prepared: PreparedIngestionData) -> None:
        """Validate source-specific fields on `prepared` before opening a DB transaction."""

    async def _prepare_transaction(
        self,
        session: AsyncSession,
        prepared: PreparedIngestionData,
    ) -> list[str]:
        """Run optional pre-persist DB work and return any S3 keys to delete after commit."""
        return []

    def _apply_document_metadata(
        self,
        document: Document,
        prepared: PreparedIngestionData,
    ) -> None:
        """Apply source-specific metadata onto the `Document` row before commit."""

    async def _after_persist_commit(self, stale_s3_keys: list[str]) -> None:
        """Run optional cleanup work after the DB transaction has committed."""


def _EXPECTED_WITH_OCR_ERRORS() -> tuple[type[Exception], ...]:
    """Return expected domain/upstream exception classes for structured error logging."""
    return EXPECTED_INGESTION_ERRORS


class ResumeIngestionPipeline(IngestionPipeline):
    """Pipeline handling Resume PDF parsing, schema extraction, and atomic resume swap."""

    def __init__(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        s3_key: str,
        content_type: str | None = None,
        filename: str | None = None,
        gemini_service: ResumeExtractorPort | PdfOcrPort | EmbeddingPort | None = None,
        s3_service: ObjectStoragePort | None = None,
        request_id: str | None = None,
        session_factory: SessionFactory | None = None,
    ) -> None:
        super().__init__(
            candidate_id=candidate_id,
            document_id=document_id,
            source_type="resume",
            gemini_service=gemini_service,  # type: ignore[arg-type]
            request_id=request_id,
            session_factory=session_factory,
        )
        self.s3_key = s3_key
        self.content_type = content_type
        self.filename = filename
        self.s3: ObjectStoragePort = s3_service or S3StorageService()

    def _build_trace_input(self) -> dict[str, Any]:
        return {
            "document_id": str(self.document_id),
            "source_type": "resume",
            "filename": self.filename,
        }

    async def _prepare_chunks(self) -> PreparedIngestionData:
        sanitized_pages, injection_flags = await download_parse_and_sanitize_pdf(
            s3_service=self.s3,
            s3_key=self.s3_key,
            source_type="resume",
            content_type=self.content_type,
            filename=self.filename,
            gemini=self.gemini,
        )
        combined_markdown = "\n\n".join(page.text for page in sanitized_pages)
        extracted_profile = await self.gemini.extract_resume_schema(combined_markdown)
        chunk_payloads = chunk_resume(extracted_profile, sanitized_pages=sanitized_pages)
        if not chunk_payloads:
            raise ValueError("Resume produced zero indexable chunks after sanitization.")

        return PreparedIngestionData(
            chunk_payloads=chunk_payloads,
            injection_flags=injection_flags,
            extracted_profile=extracted_profile,
        )

    def _validate_prepared_data(self, prepared: PreparedIngestionData) -> None:
        if prepared.extracted_profile is None:
            raise RuntimeError("Resume ingestion missing extracted portfolio schema.")

    async def _prepare_transaction(
        self,
        session: AsyncSession,
        prepared: PreparedIngestionData,
    ) -> list[str]:
        """Lock candidate row, remove superseded resume records, and update `profile_json`."""
        assert prepared.extracted_profile is not None
        candidate_repo = CandidateRepository(session)
        doc_repo = DocumentRepository(session)

        # Lock candidate row so concurrent replacement finishes cleanly in one transaction.
        await candidate_repo.lock_for_update(self.candidate_id)

        previous_documents = await doc_repo.list_resume_docs(
            self.candidate_id,
            exclude_doc_id=self.document_id,
        )
        stale_s3_keys = [
            previous_doc.s3_key for previous_doc in previous_documents if previous_doc.s3_key
        ]

        await doc_repo.delete_superseded_resume_chunks(
            self.candidate_id,
            keep_document_id=self.document_id,
        )
        for previous_document in previous_documents:
            await session.delete(previous_document)

        await candidate_repo.update_profile_json(
            self.candidate_id,
            prepared.extracted_profile.model_dump(),
        )
        return stale_s3_keys

    async def _after_persist_commit(self, stale_s3_keys: list[str]) -> None:
        # Delete superseded S3 objects only after DB commit succeeds so rollback cannot
        # leave a surviving DB document pointing at a deleted S3 file.
        if stale_s3_keys:
            await delete_s3_objects_best_effort(self.s3, stale_s3_keys, skip_key=self.s3_key)


class SupportingPdfIngestionPipeline(IngestionPipeline):
    """Pipeline handling page-preserving Research, Project, and Architecture PDF ingestion."""

    def __init__(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        source_type: str,
        title: str,
        s3_key: str,
        content_type: str | None = None,
        filename: str | None = None,
        gemini_service: PdfOcrPort | EmbeddingPort | None = None,
        s3_service: ObjectStoragePort | None = None,
        request_id: str | None = None,
        session_factory: SessionFactory | None = None,
    ) -> None:
        super().__init__(
            candidate_id=candidate_id,
            document_id=document_id,
            source_type=source_type,
            gemini_service=gemini_service,  # type: ignore[arg-type]
            request_id=request_id,
            session_factory=session_factory,
        )
        self.title = title
        self.s3_key = s3_key
        self.content_type = content_type
        self.filename = filename
        self.s3: ObjectStoragePort = s3_service or S3StorageService()

    def _build_trace_input(self) -> dict[str, Any]:
        return {
            "document_id": str(self.document_id),
            "source_type": self.source_type,
            "title": self.title,
        }

    async def _prepare_chunks(self) -> PreparedIngestionData:
        sanitized_pages, injection_flags = await download_parse_and_sanitize_pdf(
            s3_service=self.s3,
            s3_key=self.s3_key,
            source_type=self.source_type,
            content_type=self.content_type,
            filename=self.filename,
            gemini=self.gemini,
        )
        chunk_payloads = chunk_pdf_pages(self.source_type, self.title, sanitized_pages)
        if not chunk_payloads:
            raise ValueError("PDF produced zero indexable chunks after sanitization.")

        return PreparedIngestionData(
            chunk_payloads=chunk_payloads,
            injection_flags=injection_flags,
        )


class GitHubRepoIngestionPipeline(IngestionPipeline):
    """Pipeline handling GitHub repository Markdown fetch, sanitization, and indexing."""

    def __init__(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        repo_full_name: str,
        encrypted_github_token: str,
        pre_fetched_bundle: GitHubRepoBundle | None = None,
        gemini_service: EmbeddingPort | None = None,
        github_service: GitHubProviderPort | None = None,
        request_id: str | None = None,
        session_factory: SessionFactory | None = None,
        token_decryptor: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__(
            candidate_id=candidate_id,
            document_id=document_id,
            source_type="github_markdown",
            gemini_service=gemini_service,
            request_id=request_id,
            session_factory=session_factory,
        )
        self.repo_full_name = repo_full_name
        self.encrypted_github_token = encrypted_github_token
        self.pre_fetched_bundle = pre_fetched_bundle
        self.github: GitHubProviderPort = github_service or GitHubSyncService()
        self._decrypt_token = token_decryptor or decrypt_token

    def _build_trace_input(self) -> dict[str, Any]:
        return {
            "document_id": str(self.document_id),
            "source_type": "github_markdown",
            "repo": self.repo_full_name,
        }

    async def _prepare_chunks(self) -> PreparedIngestionData:
        repo_bundle = self.pre_fetched_bundle
        if repo_bundle is None:
            access_token = self._decrypt_token(self.encrypted_github_token)
            repo_bundle = await self.github.fetch_repo_markdown_bundle(
                access_token,
                self.repo_full_name,
            )

        chunk_payloads: list[ChunkPayload] = []
        injection_flags: list[dict[str, Any]] = []

        for markdown_file in repo_bundle.files:
            cleaned_markdown, file_flags = sanitize_text(
                markdown_file.content,
                source_type="github_markdown",
            )
            for flag in file_flags:
                injection_flags.append({**flag, "file_path": markdown_file.path})
            if cleaned_markdown:
                chunk_payloads.extend(
                    chunk_github_markdown(
                        repo=repo_bundle.repo,
                        file_path=markdown_file.path,
                        markdown_text=cleaned_markdown,
                        source_url=markdown_file.source_url,
                    )
                )

        if not chunk_payloads:
            raise ValueError(
                f"No Markdown docs (README.md, ARCHITECTURE.md, docs/**/*.md) "
                f"found in {self.repo_full_name}."
            )

        return PreparedIngestionData(
            chunk_payloads=chunk_payloads,
            injection_flags=injection_flags,
            repo_bundle=repo_bundle,
        )

    def _apply_document_metadata(
        self,
        document: Document,
        prepared: PreparedIngestionData,
    ) -> None:
        if prepared.repo_bundle is not None:
            document.github_commit_sha = prepared.repo_bundle.commit_sha
            document.source_url = prepared.repo_bundle.html_url


class IngestionPipelineFactory:
    """Factory centralizing construction of source-specific `IngestionPipeline` instances."""

    def __init__(
        self,
        *,
        session_factory: SessionFactory | None = None,
        token_decryptor: Callable[[str], str] | None = None,
    ) -> None:
        """Configure shared session and token-decryption providers for created pipelines."""
        self._session_factory = session_factory
        self._token_decryptor = token_decryptor

    def create_resume_pipeline(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        s3_key: str,
        content_type: str | None = None,
        filename: str | None = None,
        gemini_service: ResumeExtractorPort | PdfOcrPort | EmbeddingPort | None = None,
        s3_service: ObjectStoragePort | None = None,
        request_id: str | None = None,
    ) -> ResumeIngestionPipeline:
        """Instantiate a `ResumeIngestionPipeline`."""
        return ResumeIngestionPipeline(
            candidate_id=candidate_id,
            document_id=document_id,
            s3_key=s3_key,
            content_type=content_type,
            filename=filename,
            gemini_service=gemini_service,
            s3_service=s3_service,
            request_id=request_id,
            session_factory=self._session_factory,
        )

    def create_supporting_pdf_pipeline(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        source_type: str,
        title: str,
        s3_key: str,
        content_type: str | None = None,
        filename: str | None = None,
        gemini_service: PdfOcrPort | EmbeddingPort | None = None,
        s3_service: ObjectStoragePort | None = None,
        request_id: str | None = None,
    ) -> SupportingPdfIngestionPipeline:
        """Instantiate a `SupportingPdfIngestionPipeline`."""
        return SupportingPdfIngestionPipeline(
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
            session_factory=self._session_factory,
        )

    def create_github_repo_pipeline(
        self,
        *,
        candidate_id: UUID,
        document_id: UUID,
        repo_full_name: str,
        encrypted_github_token: str,
        pre_fetched_bundle: GitHubRepoBundle | None = None,
        gemini_service: EmbeddingPort | None = None,
        github_service: GitHubProviderPort | None = None,
        request_id: str | None = None,
    ) -> GitHubRepoIngestionPipeline:
        """Instantiate a `GitHubRepoIngestionPipeline`."""
        return GitHubRepoIngestionPipeline(
            candidate_id=candidate_id,
            document_id=document_id,
            repo_full_name=repo_full_name,
            encrypted_github_token=encrypted_github_token,
            pre_fetched_bundle=pre_fetched_bundle,
            gemini_service=gemini_service,
            github_service=github_service,
            request_id=request_id,
            session_factory=self._session_factory,
            token_decryptor=self._token_decryptor,
        )
