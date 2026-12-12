"""Repository for tenant-scoped `Document` and `Chunk` persistence operations."""

from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.domain.models import ChunkPayload
from app.models.chunk import Chunk
from app.models.document import Document


class DocumentRepository:
    """Encapsulates tenant-isolated `Document` and `Chunk` queries and writes."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active `AsyncSession`."""
        self._session = session

    async def get_for_candidate(self, candidate_id: UUID, document_id: UUID) -> Document:
        """Fetch a candidate-owned document or raise `NotFoundError`."""
        result = await self._session.execute(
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

    async def get_for_candidate_optional(
        self,
        candidate_id: UUID,
        document_id: UUID,
    ) -> Document | None:
        """Fetch a candidate-owned document or return `None` if absent."""
        result = await self._session.execute(
            select(Document).where(
                Document.id == document_id,
                Document.candidate_id == candidate_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_candidate(self, candidate_id: UUID) -> list[Document]:
        """List all documents belonging to `candidate_id`, newest first."""
        stmt = (
            select(Document)
            .where(Document.candidate_id == candidate_id)
            .order_by(Document.created_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_indexed_for_candidate(self, candidate_id: UUID) -> list[Document]:
        """List all `'indexed'` documents belonging to `candidate_id`, newest first."""
        stmt = (
            select(Document)
            .where(
                Document.candidate_id == candidate_id,
                Document.status == "indexed",
            )
            .order_by(Document.created_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_by_source_type(self, candidate_id: UUID) -> dict[str, int]:
        """Return document counts grouped by `source_type` for `candidate_id`."""
        stmt = (
            select(Document.source_type, func.count(Document.id))
            .where(Document.candidate_id == candidate_id)
            .group_by(Document.source_type)
        )
        rows = (await self._session.execute(stmt)).all()
        return {str(source_type): int(count) for source_type, count in rows}

    async def get_github_doc(self, candidate_id: UUID, repo_name: str) -> Document | None:
        """Return an existing `github_markdown` document for `repo_name`, if any."""
        stmt = select(Document).where(
            Document.candidate_id == candidate_id,
            Document.source_type == "github_markdown",
            Document.github_repo == repo_name,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def has_active_resume_parse(self, candidate_id: UUID) -> bool:
        """Return True if a resume document is currently `'queued'` or `'parsing'`."""
        stmt = select(Document.id).where(
            Document.candidate_id == candidate_id,
            Document.source_type == "resume",
            Document.status.in_(["queued", "parsing"]),
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def has_indexed_resume(self, candidate_id: UUID) -> bool:
        """Return True if at least one `'indexed'` resume remains for `candidate_id`."""
        stmt = (
            select(Document.id)
            .where(
                Document.candidate_id == candidate_id,
                Document.source_type == "resume",
                Document.status == "indexed",
            )
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def list_resume_docs(
        self,
        candidate_id: UUID,
        *,
        status: str | None = None,
        exclude_doc_id: UUID | None = None,
    ) -> list[Document]:
        """List resume documents for `candidate_id` optionally filtered by status or exclusion."""
        stmt = select(Document).where(
            Document.candidate_id == candidate_id,
            Document.source_type == "resume",
        )
        if status is not None:
            stmt = stmt.where(Document.status == status)
        if exclude_doc_id is not None:
            stmt = stmt.where(Document.id != exclude_doc_id)
        return list((await self._session.execute(stmt)).scalars().all())

    async def delete_chunks_for_document(self, candidate_id: UUID, document_id: UUID) -> None:
        """Delete all chunks belonging to a single candidate document."""
        await self._session.execute(
            delete(Chunk).where(
                Chunk.document_id == document_id,
                Chunk.candidate_id == candidate_id,
            )
        )

    async def delete_chunks_for_documents(
        self,
        candidate_id: UUID,
        document_ids: list[UUID],
    ) -> None:
        """Delete all chunks belonging to a list of candidate documents."""
        if not document_ids:
            return
        await self._session.execute(
            delete(Chunk).where(
                Chunk.candidate_id == candidate_id,
                Chunk.document_id.in_(document_ids),
            )
        )

    async def delete_superseded_resume_chunks(
        self,
        candidate_id: UUID,
        *,
        keep_document_id: UUID,
    ) -> None:
        """Delete resume chunks other than `keep_document_id`."""
        await self._session.execute(
            delete(Chunk).where(
                Chunk.candidate_id == candidate_id,
                Chunk.source_type == "resume",
                Chunk.document_id != keep_document_id,
            )
        )

    async def replace_chunks_and_mark_indexed(
        self,
        *,
        candidate_id: UUID,
        document: Document,
        chunk_payloads: list[ChunkPayload],
        embedding_vectors: list[list[float]],
        injection_flags: list[dict[str, Any]],
    ) -> None:
        """Replace a document's chunks with embedded vectors and mark it `'indexed'`."""
        if len(chunk_payloads) != len(embedding_vectors):
            raise RuntimeError("Mismatch between chunk count and embedding count.")

        await self.delete_chunks_for_document(candidate_id, document.id)

        for payload, embedding_vector in zip(chunk_payloads, embedding_vectors, strict=True):
            self._session.add(
                Chunk(
                    candidate_id=candidate_id,
                    document_id=document.id,
                    source_type=payload.source_type,
                    section_label=payload.section_label,
                    page_number=payload.page_number,
                    content=payload.content,
                    token_count=payload.token_count,
                    embedding=embedding_vector,
                    metadata_json=payload.metadata_json,
                )
            )

        document.status = "indexed"
        document.injection_flags = injection_flags
        document.error_message = None
