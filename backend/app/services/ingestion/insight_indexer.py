"""Synchronous CareerInsight sanitization, chunking, embedding, and indexing."""

import time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_request_context
from app.core.tracing import TelemetryTracer, get_tracer
from app.domain.ports import EmbeddingPort
from app.models.career_insight import CareerInsight
from app.models.document import Document
from app.repositories.document_repo import DocumentRepository
from app.services.chunker import chunk_career_insight
from app.services.gemini import GeminiService
from app.services.ingestion.document_lifecycle import persist_chunks_and_mark_indexed
from app.services.sanitizer import sanitize_text

_MAX_DOCUMENT_TITLE_LENGTH = 255


async def _resolve_or_create_insight_document(
    session: AsyncSession,
    candidate_id: UUID,
    insight: CareerInsight,
) -> Document:
    """Load the existing linked Document for an insight, or create a new `'parsing'` row."""
    document: Document | None = None
    if insight.document_id is not None:
        document = await DocumentRepository(session).get_for_candidate_optional(
            candidate_id,
            insight.document_id,
        )

    truncated_title = insight.question_prompt[:_MAX_DOCUMENT_TITLE_LENGTH]
    if document is None:
        document = Document(
            candidate_id=candidate_id,
            source_type="career_insight",
            title=truncated_title,
            status="parsing",
        )
        session.add(document)
        await session.flush()
        insight.document_id = document.id
        return document

    document.title = truncated_title
    document.status = "parsing"
    return document


async def index_career_insight(
    session: AsyncSession,
    candidate_id: UUID,
    insight: CareerInsight,
    gemini_service: EmbeddingPort | None = None,
    tracer: TelemetryTracer | None = None,
) -> CareerInsight:
    """Sanitize, chunk, embed, and index a candidate CareerInsight synchronously."""
    gemini = gemini_service or GeminiService()
    active_tracer = tracer or get_tracer()
    start_time = time.perf_counter()

    with active_tracer.trace_request(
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
        injection_flags = prompt_flags + answer_flags

        insight.question_prompt = cleaned_prompt or insight.question_prompt
        insight.answer_text = cleaned_answer or insight.answer_text

        try:
            document = await _resolve_or_create_insight_document(
                session,
                candidate_id,
                insight,
            )
            chunk_payloads = chunk_career_insight(
                category=insight.category,
                question_prompt=insight.question_prompt,
                answer_text=insight.answer_text,
            )
            embedding_vectors = await gemini.embed_texts(
                [(chunk.section_label, chunk.content) for chunk in chunk_payloads]
            )

            await persist_chunks_and_mark_indexed(
                session=session,
                candidate_id=candidate_id,
                document=document,
                chunk_payloads=chunk_payloads,
                embedding_vectors=embedding_vectors,
                injection_flags=injection_flags,
            )
            await session.commit()
            await session.refresh(insight)
        except Exception:
            await session.rollback()
            raise

        duration_ms = round(max(0.0, time.perf_counter() - start_time) * 1000, 2)
        trace.update(
            output={
                "status": "indexed",
                "chunk_count": len(chunk_payloads),
                "injection_flag_count": len(injection_flags),
            },
            metadata={"document_id": str(document.id), "duration_ms": duration_ms},
        )
        return insight
