"""Async document ingestion pipelines for resumes, PDFs, GitHub docs, and insights."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import httpx
from botocore.exceptions import BotoCoreError, ClientError
from google.genai.errors import APIError
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.core.logging import (
    bind_request_context,
    clear_request_context,
    get_logger,
    get_request_context,
)
from app.core.s3_client import S3StorageService
from app.core.security import SecurityError, decrypt_token
from app.core.tracing import get_tracer
from app.models.candidate import Candidate
from app.models.career_insight import CareerInsight
from app.models.chunk import Chunk
from app.models.document import Document
from app.services.chunker import (
    ChunkPayload,
    chunk_career_insight,
    chunk_github_markdown,
    chunk_pdf_pages,
    chunk_resume,
)
from app.services.gemini import GeminiService, GeminiServiceError
from app.services.github_sync import GitHubRepoBundle, GitHubSyncError, GitHubSyncService
from app.services.parser import (
    ParsedPage,
    PDFValidationError,
    parse_pdf_bytes,
    render_pdf_pages_png,
)
from app.services.sanitizer import sanitize_text

logger = get_logger(__name__)

_EXPECTED_INGESTION_ERRORS = (
    AppError,
    PDFValidationError,
    GeminiServiceError,
    GitHubSyncError,
    SecurityError,
    APIError,
    BotoCoreError,
    ClientError,
    SQLAlchemyError,
    httpx.HTTPError,
    TimeoutError,
    LookupError,
    ValueError,
    OSError,
)

_RESUME_PARSE_LOCKS: dict[UUID, asyncio.Lock] = {}


class ResumeAlreadyParsingError(ConflictError, RuntimeError):
    """Raised when a candidate uploads a resume while another resume is queued or parsing."""

    default_status_code = 409
    default_error_code = "resume_already_parsing"


def _format_ingestion_error_message(exc: Exception) -> str:
    """Return a sanitized, concise error string safe for candidate UI display."""
    if isinstance(exc, AppError):
        return exc.message[:1000]
    if isinstance(exc, APIError):
        code = getattr(exc, "code", None)
        suffix = f" ({code})" if code is not None else ""
        return f"AI provider error{suffix} during document processing. Please retry."
    if isinstance(exc, (TimeoutError, httpx.TimeoutException)):
        return "Document processing timed out while contacting an upstream service. Please retry."
    if isinstance(exc, (BotoCoreError, ClientError)):
        return "Document storage transfer failed. Please retry."
    if isinstance(exc, SQLAlchemyError):
        return "Database error while saving indexed document. Please retry."
    if isinstance(exc, (ValueError, LookupError)):
        return str(exc)[:1000]
    return "Unexpected processing error. Please retry or re-upload the document."


def _get_resume_lock(candidate_id: UUID) -> asyncio.Lock:
    """Return the per-candidate asyncio lock serializing resume ingestion in-process."""
    lock = _RESUME_PARSE_LOCKS.get(candidate_id)
    if lock is None:
        lock = asyncio.Lock()
        _RESUME_PARSE_LOCKS[candidate_id] = lock
    return lock


async def assert_no_active_resume_parse(session: AsyncSession, candidate_id: UUID) -> None:
    """Reject new resume uploads if another resume is already queued or parsing."""
    active_stmt = select(Document.id).where(
        Document.candidate_id == candidate_id,
        Document.source_type == "resume",
        Document.status.in_(["queued", "parsing"]),
    )
    if (await session.execute(active_stmt)).scalar_one_or_none() is not None:
        raise ResumeAlreadyParsingError(
            "A resume is already being parsed. Please wait until it completes before uploading a new one."
        )


async def queue_resume_document(
    session: AsyncSession,
    candidate_id: UUID,
    new_doc_id: UUID,
    new_s3_key: str,
    title: str,
) -> list[str]:
    """Atomically reject concurrent parses and queue a new resume without deleting active resume data.

    Only previously failed resume attempts are cleaned up on queue; any existing indexed
    resume document, chunks, S3 object, and `profile_json` remain intact until the new
    resume finishes parsing, extraction, and embedding.
    """
    await session.execute(
        select(Candidate.id).where(Candidate.id == candidate_id).with_for_update()
    )
    await assert_no_active_resume_parse(session, candidate_id)

    failed_docs = (
        await session.execute(
            select(Document).where(
                Document.candidate_id == candidate_id,
                Document.source_type == "resume",
                Document.status == "failed",
            )
        )
    ).scalars().all()
    failed_s3_keys = [d.s3_key for d in failed_docs if d.s3_key]

    if failed_docs:
        failed_doc_ids = [d.id for d in failed_docs]
        await session.execute(
            delete(Chunk).where(
                Chunk.candidate_id == candidate_id,
                Chunk.document_id.in_(failed_doc_ids),
            )
        )
        for failed_doc in failed_docs:
            await session.delete(failed_doc)

    session.add(
        Document(
            id=new_doc_id,
            candidate_id=candidate_id,
            source_type="resume",
            title=title,
            s3_key=new_s3_key,
            status="queued",
        )
    )
    await session.commit()
    return failed_s3_keys


async def _get_candidate_document(
    session: AsyncSession,
    candidate_id: UUID,
    document_id: UUID,
) -> Document:
    """Fetch a candidate-owned document or raise `NotFoundError`."""
    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.candidate_id == candidate_id,
        )
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise NotFoundError(
            "Document not found.",
            internal_message=f"Document {document_id} not found for candidate {candidate_id}.",
        )
    return document


async def _bump_index_version(session: AsyncSession, candidate_id: UUID) -> None:
    """Increment `candidates.index_version` to invalidate stale Redis RAG/JD caches."""
    await session.execute(
        update(Candidate)
        .where(Candidate.id == candidate_id)
        .values(index_version=Candidate.index_version + 1)
    )


async def _persist_chunks_and_mark_indexed(
    session: AsyncSession,
    candidate_id: UUID,
    document: Document,
    chunk_payloads: list[ChunkPayload],
    embeddings: list[list[float]],
    injection_flags: list[dict[str, Any]],
) -> None:
    """Replace a document's chunks with embedded vectors, mark it indexed, and bump version."""
    if len(chunk_payloads) != len(embeddings):
        raise RuntimeError("Mismatch between chunk count and embedding count.")

    await session.execute(
        delete(Chunk).where(
            Chunk.document_id == document.id,
            Chunk.candidate_id == candidate_id,
        )
    )

    for payload, vector in zip(chunk_payloads, embeddings, strict=True):
        session.add(
            Chunk(
                candidate_id=candidate_id,
                document_id=document.id,
                source_type=payload.source_type,
                section_label=payload.section_label,
                page_number=payload.page_number,
                content=payload.content,
                token_count=payload.token_count,
                embedding=vector,
                metadata_json=payload.metadata_json,
            )
        )

    document.status = "indexed"
    document.injection_flags = injection_flags
    document.error_message = None
    await _bump_index_version(session, candidate_id)


async def _mark_document_parsing(candidate_id: UUID, document_id: UUID) -> None:
    """Transition a candidate document status to `'parsing'` in an isolated session."""
    async with AsyncSessionLocal() as session:
        doc = await _get_candidate_document(session, candidate_id, document_id)
        doc.status = "parsing"
        await session.commit()


async def _mark_document_failed(
    candidate_id: UUID,
    document_id: UUID,
    error_message: str,
) -> None:
    """Persist `'failed'` status and truncated error details on a document."""
    try:
        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(Document).where(
                    Document.id == document_id,
                    Document.candidate_id == candidate_id,
                )
            )
            doc = result.scalar_one_or_none()
            if doc is not None:
                doc.status = "failed"
                doc.error_message = error_message[:1000]
                await session.commit()
    except SQLAlchemyError:
        logger.exception(
            "ingestion_mark_failed_db_error",
            candidate_id=str(candidate_id),
            document_id=str(document_id),
        )


async def _parse_pdf_with_ocr_fallback(
    pdf_bytes: bytes,
    *,
    content_type: str | None,
    filename: str | None,
    gemini: GeminiService,
) -> list[ParsedPage]:
    """Parse selectable PDF text first; fall back to Gemini vision OCR for scanned PDFs."""
    try:
        return await asyncio.to_thread(
            parse_pdf_bytes,
            pdf_bytes,
            content_type=content_type,
            filename=filename,
        )
    except PDFValidationError as exc:
        if "no extractable text" not in str(exc).lower():
            raise
        if not gemini._settings.GEMINI_API_KEY and gemini._client is None:
            raise
        page_images = await asyncio.to_thread(render_pdf_pages_png, pdf_bytes, 10)
        ocr_pages = await gemini.ocr_pdf_page_images(page_images)
        parsed = [
            ParsedPage(page_number=p, text=txt, raw_text=txt)
            for p, txt in ocr_pages
            if txt.strip()
        ]
        if not parsed:
            raise
        return parsed


def _sanitize_pages(
    pages: list[ParsedPage],
    source_type: str = "resume",
) -> tuple[list[ParsedPage], list[dict[str, Any]]]:
    """Run prompt-injection sanitization on both Markdown and raw PDF text layers."""
    sanitized_pages: list[ParsedPage] = []
    all_flags: list[dict[str, Any]] = []
    for page in pages:
        cleaned, flags = sanitize_text(page.text, source_type=source_type)
        seen_excerpts = {
            (flag.get("type"), flag.get("excerpt"))
            for flag in flags
        }
        for flag in flags:
            all_flags.append({**flag, "page_number": page.page_number})

        # Also audit raw PDF text layer to flag hidden white/tiny text omitted by layout parsers
        if page.raw_text:
            _, raw_flags = sanitize_text(page.raw_text, source_type=source_type)
            for flag in raw_flags:
                key = (flag.get("type"), flag.get("excerpt"))
                if key not in seen_excerpts:
                    seen_excerpts.add(key)
                    all_flags.append(
                        {**flag, "page_number": page.page_number, "hidden_layer": True}
                    )

        if cleaned:
            sanitized_pages.append(ParsedPage(page_number=page.page_number, text=cleaned))
    return sanitized_pages, all_flags


def _record_ingestion_success(
    trace: Any,
    *,
    document_id: UUID,
    chunk_count: int,
    flag_count: int,
    start: float,
) -> float:
    """Record completion trace output for an indexed document, returning duration in ms."""
    duration_ms = round(max(0.0, time.perf_counter() - start) * 1000, 2)
    trace.update(
        output={
            "status": "indexed",
            "chunk_count": chunk_count,
            "injection_flag_count": flag_count,
        },
        metadata={"document_id": str(document_id), "duration_ms": duration_ms},
    )
    return duration_ms


async def _run_tracked_ingestion(
    *,
    candidate_id: UUID,
    document_id: UUID,
    source_type: str,
    request_id: str | None,
    trace_input: dict[str, Any],
    work: Callable[[], Awaitable[tuple[int, int]]],
) -> None:
    """Execute an ingestion worker with tracing, metrics, logging, and failure persistence."""
    start = time.perf_counter()
    bind_request_context(request_id=request_id, candidate_id=str(candidate_id))
    tracer = get_tracer()

    try:
        with tracer.trace_request(
            "ingest-document",
            as_type="chain",
            user_id=str(candidate_id),
            tags=["feature:ingestion", f"source:{source_type}"],
            input_data=trace_input,
            metadata={
                "request_id": request_id,
                "document_id": str(document_id),
                "source_type": source_type,
            },
        ) as trace:
            await _mark_document_parsing(candidate_id, document_id)
            chunk_count, flag_count = await work()
            duration_ms = _record_ingestion_success(
                trace,
                document_id=document_id,
                chunk_count=chunk_count,
                flag_count=flag_count,
                start=start,
            )
            logger.info(
                "ingestion_job_completed",
                source_type=source_type,
                document_id=str(document_id),
                chunk_count=chunk_count,
                injection_flag_count=flag_count,
                duration_ms=duration_ms,
            )
    except asyncio.CancelledError:
        raise
    except _EXPECTED_INGESTION_ERRORS as exc:
        logger.error(
            "ingestion_job_failed",
            source_type=source_type,
            document_id=str(document_id),
            error_type=type(exc).__name__,
            error=str(exc),
        )
        await _mark_document_failed(
            candidate_id,
            document_id,
            _format_ingestion_error_message(exc),
        )
    except Exception as exc:
        logger.exception(
            "ingestion_job_unexpected_error",
            source_type=source_type,
            document_id=str(document_id),
            error_type=type(exc).__name__,
        )
        await _mark_document_failed(
            candidate_id,
            document_id,
            _format_ingestion_error_message(exc),
        )
    finally:
        tracer.flush()
        clear_request_context()


async def delete_s3_objects_best_effort(
    s3_service: S3StorageService,
    keys: list[str],
    *,
    skip_key: str | None = None,
) -> None:
    """Delete superseded S3 objects after DB commit without failing the caller on S3 errors."""
    for old_key in keys:
        if not old_key or old_key == skip_key:
            continue
        try:
            await s3_service.delete_object(old_key)
        except (BotoCoreError, ClientError) as exc:
            logger.warning("old_resume_s3_cleanup_failed", s3_key=old_key, error=str(exc))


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
    gemini = gemini_service or GeminiService()
    s3 = s3_service or S3StorageService()

    async def _run() -> tuple[int, int]:
        """Execute resume download, OCR/parse, sanitization, schema extraction, and indexing."""
        pdf_bytes = await s3.download_bytes(s3_key)
        raw_pages = await _parse_pdf_with_ocr_fallback(
            pdf_bytes,
            content_type=content_type,
            filename=filename,
            gemini=gemini,
        )
        sanitized_pages, flags = _sanitize_pages(raw_pages, source_type="resume")
        combined_markdown = "\n\n".join(page.text for page in sanitized_pages)

        profile = await gemini.extract_resume_schema(combined_markdown)
        chunk_payloads = chunk_resume(profile, sanitized_pages=sanitized_pages)
        if not chunk_payloads:
            raise ValueError("Resume produced zero indexable chunks after sanitization.")
        embeddings = await gemini.embed_texts(
            [(chunk.section_label, chunk.content) for chunk in chunk_payloads]
        )

        old_s3_keys: list[str] = []
        async with AsyncSessionLocal() as session:
            await session.execute(
                select(Candidate.id).where(Candidate.id == candidate_id).with_for_update()
            )
            doc = await _get_candidate_document(session, candidate_id, document_id)

            prev_docs = (
                await session.execute(
                    select(Document).where(
                        Document.candidate_id == candidate_id,
                        Document.source_type == "resume",
                        Document.id != document_id,
                    )
                )
            ).scalars().all()
            old_s3_keys = [d.s3_key for d in prev_docs if d.s3_key]

            await session.execute(
                delete(Chunk).where(
                    Chunk.candidate_id == candidate_id,
                    Chunk.source_type == "resume",
                    Chunk.document_id != document_id,
                )
            )
            for old_doc in prev_docs:
                await session.delete(old_doc)

            await session.execute(
                update(Candidate)
                .where(Candidate.id == candidate_id)
                .values(profile_json=profile.model_dump())
            )
            await _persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=candidate_id,
                document=doc,
                chunk_payloads=chunk_payloads,
                embeddings=embeddings,
                injection_flags=flags,
            )
            await session.commit()

        await delete_s3_objects_best_effort(s3, old_s3_keys, skip_key=s3_key)
        return len(chunk_payloads), len(flags)

    async with _get_resume_lock(candidate_id):
        await _run_tracked_ingestion(
            candidate_id=candidate_id,
            document_id=document_id,
            source_type="resume",
            request_id=request_id,
            trace_input={
                "document_id": str(document_id),
                "source_type": "resume",
                "filename": filename,
            },
            work=_run,
        )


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
    gemini = gemini_service or GeminiService()
    s3 = s3_service or S3StorageService()

    async def _run() -> tuple[int, int]:
        """Execute supporting PDF download, OCR/parse, sanitization, chunking, and indexing."""
        pdf_bytes = await s3.download_bytes(s3_key)
        raw_pages = await _parse_pdf_with_ocr_fallback(
            pdf_bytes,
            content_type=content_type,
            filename=filename,
            gemini=gemini,
        )
        sanitized_pages, flags = _sanitize_pages(raw_pages, source_type=source_type)
        chunk_payloads = chunk_pdf_pages(source_type, title, sanitized_pages)
        if not chunk_payloads:
            raise ValueError("PDF produced zero indexable chunks after sanitization.")

        embeddings = await gemini.embed_texts(
            [(chunk.section_label, chunk.content) for chunk in chunk_payloads]
        )

        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
            await _persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=candidate_id,
                document=doc,
                chunk_payloads=chunk_payloads,
                embeddings=embeddings,
                injection_flags=flags,
            )
            await session.commit()
        return len(chunk_payloads), len(flags)

    await _run_tracked_ingestion(
        candidate_id=candidate_id,
        document_id=document_id,
        source_type=source_type,
        request_id=request_id,
        trace_input={
            "document_id": str(document_id),
            "source_type": source_type,
            "title": title,
        },
        work=_run,
    )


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
    gemini = gemini_service or GeminiService()
    github = github_service or GitHubSyncService()

    async def _run() -> tuple[int, int]:
        """Execute GitHub Markdown fetch, sanitization, heading chunking, and indexing."""
        bundle = pre_fetched_bundle
        if bundle is None:
            token = decrypt_token(encrypted_github_token)
            bundle = await github.fetch_repo_markdown_bundle(token, repo_full_name)

        all_chunks: list[ChunkPayload] = []
        all_flags: list[dict[str, Any]] = []

        for md_file in bundle.files:
            cleaned_md, flags = sanitize_text(md_file.content, source_type="github_markdown")
            for flag in flags:
                all_flags.append({**flag, "file_path": md_file.path})
            if cleaned_md:
                all_chunks.extend(
                    chunk_github_markdown(
                        repo=bundle.repo,
                        file_path=md_file.path,
                        markdown_text=cleaned_md,
                        source_url=md_file.source_url,
                    )
                )

        if not all_chunks:
            raise ValueError(
                f"No Markdown docs (README.md, ARCHITECTURE.md, docs/**/*.md) found in {repo_full_name}."
            )

        embeddings = await gemini.embed_texts(
            [(chunk.section_label, chunk.content) for chunk in all_chunks]
        )

        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
            doc.github_commit_sha = bundle.commit_sha
            doc.source_url = bundle.html_url
            await _persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=candidate_id,
                document=doc,
                chunk_payloads=all_chunks,
                embeddings=embeddings,
                injection_flags=all_flags,
            )
            await session.commit()
        return len(all_chunks), len(all_flags)

    await _run_tracked_ingestion(
        candidate_id=candidate_id,
        document_id=document_id,
        source_type="github_markdown",
        request_id=request_id,
        trace_input={
            "document_id": str(document_id),
            "source_type": "github_markdown",
            "repo": repo_full_name,
        },
        work=_run,
    )


async def index_career_insight(
    session: AsyncSession,
    candidate_id: UUID,
    insight: CareerInsight,
    gemini_service: GeminiService | None = None,
) -> CareerInsight:
    """Sanitize, chunk, embed, and index a candidate CareerInsight synchronously."""
    gemini = gemini_service or GeminiService()
    start = time.perf_counter()

    tracer = get_tracer()
    with tracer.trace_request(
        "ingest-document",
        as_type="chain",
        user_id=str(candidate_id),
        tags=["feature:ingestion", "source:career_insight"],
        input_data={"source_type": "career_insight", "category": insight.category},
        metadata={
            "request_id": get_request_context().get("request_id"),
            "source_type": "career_insight",
        },
    ) as trace:
        cleaned_prompt, prompt_flags = sanitize_text(
            insight.question_prompt,
            source_type="career_insight",
        )
        cleaned_answer, answer_flags = sanitize_text(
            insight.answer_text,
            source_type="career_insight",
        )
        flags = prompt_flags + answer_flags

        insight.question_prompt = cleaned_prompt or insight.question_prompt
        insight.answer_text = cleaned_answer or insight.answer_text

        try:
            doc: Document | None = None
            if insight.document_id is not None:
                result = await session.execute(
                    select(Document).where(
                        Document.id == insight.document_id,
                        Document.candidate_id == candidate_id,
                    )
                )
                doc = result.scalar_one_or_none()

            if doc is None:
                doc = Document(
                    candidate_id=candidate_id,
                    source_type="career_insight",
                    title=insight.question_prompt[:255],
                    status="parsing",
                )
                session.add(doc)
                await session.flush()
                insight.document_id = doc.id
            else:
                doc.title = insight.question_prompt[:255]
                doc.status = "parsing"

            chunk_payloads = chunk_career_insight(
                category=insight.category,
                question_prompt=insight.question_prompt,
                answer_text=insight.answer_text,
            )
            embeddings = await gemini.embed_texts(
                [(chunk.section_label, chunk.content) for chunk in chunk_payloads]
            )

            await _persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=candidate_id,
                document=doc,
                chunk_payloads=chunk_payloads,
                embeddings=embeddings,
                injection_flags=flags,
            )
            await session.commit()
            await session.refresh(insight)
        except Exception:
            await session.rollback()
            raise
        _record_ingestion_success(
            trace,
            document_id=doc.id,
            chunk_count=len(chunk_payloads),
            flag_count=len(flags),
            start=start,
        )
        return insight


async def delete_document_and_cascade(
    session: AsyncSession,
    candidate_id: UUID,
    document_id: UUID,
    s3_service: S3StorageService | None = None,
) -> None:
    """Delete a candidate's document row, cascaded chunks, bump index_version, and remove S3 object."""
    doc = await _get_candidate_document(session, candidate_id, document_id)
    s3 = s3_service or S3StorageService()
    s3_key_to_delete = doc.s3_key

    is_resume = doc.source_type == "resume"
    await session.execute(
        delete(Chunk).where(
            Chunk.document_id == doc.id,
            Chunk.candidate_id == candidate_id,
        )
    )
    await session.delete(doc)
    await session.flush()

    if is_resume:
        remaining = (
            await session.execute(
                select(Document.id)
                .where(
                    Document.candidate_id == candidate_id,
                    Document.source_type == "resume",
                    Document.status == "indexed",
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if remaining is None:
            await session.execute(
                update(Candidate)
                .where(Candidate.id == candidate_id)
                .values(profile_json={})
            )

    await _bump_index_version(session, candidate_id)
    await session.commit()

    if s3_key_to_delete:
        await delete_s3_objects_best_effort(s3, [s3_key_to_delete])
