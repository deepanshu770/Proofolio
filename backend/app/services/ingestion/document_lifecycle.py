"""Atomic document queueing, chunk replacement, cascade deletion, and S3 cleanup."""

from typing import Any
from uuid import UUID

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.core.s3_client import S3StorageService
from app.domain.models import ChunkPayload
from app.domain.ports import ObjectStoragePort
from app.models.document import Document
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.document_repo import DocumentRepository
from app.services.ingestion.errors import ResumeAlreadyParsingError

logger = get_logger(__name__)


async def assert_no_active_resume_parse(session: AsyncSession, candidate_id: UUID) -> None:
    """Reject new resume uploads if another resume is already queued or parsing."""
    if await DocumentRepository(session).has_active_resume_parse(candidate_id):
        raise ResumeAlreadyParsingError(
            "A resume is already being parsed. Please wait until it completes "
            "before uploading a new one."
        )


async def queue_resume_document(
    session: AsyncSession,
    candidate_id: UUID,
    new_doc_id: UUID,
    new_s3_key: str,
    title: str,
) -> list[str]:
    """Atomically reject concurrent parses and queue a new resume without removing active data.

    Only previously failed resume attempts are cleaned up on queue; any existing indexed
    resume document, chunks, S3 object, and `profile_json` stay intact until the replacement
    resume succeeds so upstream AI or storage failures never leave the candidate empty-handed.
    """
    candidate_repo = CandidateRepository(session)
    doc_repo = DocumentRepository(session)

    # Lock the candidate row in PostgreSQL to serialize concurrent resume queue requests.
    await candidate_repo.lock_for_update(candidate_id)
    await assert_no_active_resume_parse(session, candidate_id)

    failed_documents = await doc_repo.list_resume_docs(candidate_id, status="failed")
    stale_failed_s3_keys = [
        failed_doc.s3_key for failed_doc in failed_documents if failed_doc.s3_key
    ]

    if failed_documents:
        await doc_repo.delete_chunks_for_documents(
            candidate_id,
            [failed_doc.id for failed_doc in failed_documents],
        )
        for failed_document in failed_documents:
            await session.delete(failed_document)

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
    return stale_failed_s3_keys


async def persist_chunks_and_mark_indexed(
    session: AsyncSession,
    candidate_id: UUID,
    document: Document,
    chunk_payloads: list[ChunkPayload],
    embedding_vectors: list[list[float]],
    injection_flags: list[dict[str, Any]],
) -> None:
    """Replace a document's chunks with embedded vectors, mark it indexed, and bump version."""
    await DocumentRepository(session).replace_chunks_and_mark_indexed(
        candidate_id=candidate_id,
        document=document,
        chunk_payloads=chunk_payloads,
        embedding_vectors=embedding_vectors,
        injection_flags=injection_flags,
    )
    await CandidateRepository(session).bump_index_version(candidate_id)


async def delete_s3_objects_best_effort(
    s3_service: ObjectStoragePort,
    keys: list[str],
    *,
    skip_key: str | None = None,
) -> None:
    """Delete superseded S3 objects after DB commit without failing the caller on S3 errors."""
    for object_key in keys:
        if not object_key or object_key == skip_key:
            continue
        try:
            await s3_service.delete_object(object_key)
        except (BotoCoreError, ClientError) as exc:
            logger.warning("old_resume_s3_cleanup_failed", s3_key=object_key, error=str(exc))


async def delete_document_and_cascade(
    session: AsyncSession,
    candidate_id: UUID,
    document_id: UUID,
    s3_service: ObjectStoragePort | None = None,
) -> None:
    """Delete a candidate's document row, cascaded chunks, bump index_version, and remove S3 object."""
    doc_repo = DocumentRepository(session)
    candidate_repo = CandidateRepository(session)

    document = await doc_repo.get_for_candidate(candidate_id, document_id)
    s3 = s3_service or S3StorageService()
    s3_key_to_delete = document.s3_key
    is_resume = document.source_type == "resume"

    await doc_repo.delete_chunks_for_document(candidate_id, document.id)
    await session.delete(document)
    await session.flush()

    if is_resume and not await doc_repo.has_indexed_resume(candidate_id):
        # Preserve profile_json if another indexed resume remains (e.g., deleting a failed attempt).
        await candidate_repo.update_profile_json(candidate_id, {})

    await candidate_repo.bump_index_version(candidate_id)
    await session.commit()

    # Delete S3 object only after DB commit so a DB failure never leaves a dangling pointer.
    if s3_key_to_delete:
        await delete_s3_objects_best_effort(s3, [s3_key_to_delete])
