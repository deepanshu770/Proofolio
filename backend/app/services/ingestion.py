import asyncio
from typing import Any
from uuid import UUID

import httpx
from botocore.exceptions import BotoCoreError, ClientError
from google.genai.errors import APIError
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.s3_client import S3StorageService
from app.core.security import SecurityError, decrypt_token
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
from app.services.parser import ParsedPage, PDFValidationError, parse_pdf_bytes
from app.services.sanitizer import sanitize_text

_INGESTION_BOUNDARY_ERRORS = (
    PDFValidationError,
    GeminiServiceError,
    GitHubSyncError,
    SecurityError,
    APIError,
    BotoCoreError,
    ClientError,
    SQLAlchemyError,
    httpx.HTTPError,
    LookupError,
    ValueError,
    RuntimeError,
    OSError,
)


async def _get_candidate_document(
    session: AsyncSession,
    candidate_id: UUID,
    document_id: UUID,
) -> Document:
    result = await session.execute(
        select(Document).where(
            Document.id == document_id,
            Document.candidate_id == candidate_id,
        )
    )
    document = result.scalar_one_or_none()
    if document is None:
        raise LookupError(f"Document {document_id} not found for candidate {candidate_id}.")
    return document


async def _bump_index_version(session: AsyncSession, candidate_id: UUID) -> None:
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


async def _mark_document_failed(
    candidate_id: UUID,
    document_id: UUID,
    error_message: str,
) -> None:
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


def _sanitize_pages(pages: list[ParsedPage]) -> tuple[list[ParsedPage], list[dict[str, Any]]]:
    sanitized_pages: list[ParsedPage] = []
    all_flags: list[dict[str, Any]] = []
    for page in pages:
        cleaned, flags = sanitize_text(page.text)
        seen_excerpts = {
            (flag.get("type"), flag.get("excerpt"))
            for flag in flags
        }
        for flag in flags:
            all_flags.append({**flag, "page_number": page.page_number})

        # Also audit raw PDF text layer to flag hidden white/tiny text omitted by layout parsers
        if page.raw_text:
            _, raw_flags = sanitize_text(page.raw_text)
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


async def ingest_resume_document(
    candidate_id: UUID,
    document_id: UUID,
    s3_key: str,
    content_type: str | None = None,
    filename: str | None = None,
    gemini_service: GeminiService | None = None,
    s3_service: S3StorageService | None = None,
) -> None:
    """Parse, sanitize, extract structured profile JSON, chunk, and embed a Resume PDF."""
    gemini = gemini_service or GeminiService()
    s3 = s3_service or S3StorageService()

    try:
        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
            doc.status = "parsing"
            await session.commit()

        pdf_bytes = await s3.download_bytes(s3_key)
        raw_pages = await asyncio.to_thread(
            parse_pdf_bytes,
            pdf_bytes,
            content_type=content_type,
            filename=filename,
        )
        sanitized_pages, flags = _sanitize_pages(raw_pages)
        combined_markdown = "\n\n".join(page.text for page in sanitized_pages)

        profile = await gemini.extract_resume_schema(combined_markdown)
        chunk_payloads = chunk_resume(profile, sanitized_pages=sanitized_pages)
        embeddings = await gemini.embed_texts(
            [(chunk.section_label, chunk.content) for chunk in chunk_payloads]
        )

        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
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
    except _INGESTION_BOUNDARY_ERRORS as exc:
        await _mark_document_failed(candidate_id, document_id, str(exc))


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
) -> None:
    """Parse, sanitize, chunk (page-preserving), and embed a Research/Project/Arch PDF."""
    gemini = gemini_service or GeminiService()
    s3 = s3_service or S3StorageService()

    try:
        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
            doc.status = "parsing"
            await session.commit()

        pdf_bytes = await s3.download_bytes(s3_key)
        raw_pages = await asyncio.to_thread(
            parse_pdf_bytes,
            pdf_bytes,
            content_type=content_type,
            filename=filename,
        )
        sanitized_pages, flags = _sanitize_pages(raw_pages)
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
    except _INGESTION_BOUNDARY_ERRORS as exc:
        await _mark_document_failed(candidate_id, document_id, str(exc))


async def ingest_github_repo_document(
    candidate_id: UUID,
    document_id: UUID,
    repo_full_name: str,
    encrypted_github_token: str,
    pre_fetched_bundle: GitHubRepoBundle | None = None,
    gemini_service: GeminiService | None = None,
    github_service: GitHubSyncService | None = None,
) -> None:
    """Fetch repo Markdown files, sanitize, chunk by headings, and embed into chunks."""
    gemini = gemini_service or GeminiService()
    github = github_service or GitHubSyncService()

    try:
        async with AsyncSessionLocal() as session:
            doc = await _get_candidate_document(session, candidate_id, document_id)
            doc.status = "parsing"
            await session.commit()

        bundle = pre_fetched_bundle
        if bundle is None:
            token = decrypt_token(encrypted_github_token)
            bundle = await github.fetch_repo_markdown_bundle(token, repo_full_name)

        all_chunks: list[ChunkPayload] = []
        all_flags: list[dict[str, Any]] = []

        for md_file in bundle.files:
            cleaned_md, flags = sanitize_text(md_file.content)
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
    except _INGESTION_BOUNDARY_ERRORS as exc:
        await _mark_document_failed(candidate_id, document_id, str(exc))


async def index_career_insight(
    session: AsyncSession,
    candidate_id: UUID,
    insight: CareerInsight,
    gemini_service: GeminiService | None = None,
) -> CareerInsight:
    """Sanitize, chunk, embed, and index a candidate CareerInsight synchronously."""
    gemini = gemini_service or GeminiService()

    cleaned_prompt, prompt_flags = sanitize_text(insight.question_prompt)
    cleaned_answer, answer_flags = sanitize_text(insight.answer_text)
    flags = prompt_flags + answer_flags

    insight.question_prompt = cleaned_prompt or insight.question_prompt
    insight.answer_text = cleaned_answer or insight.answer_text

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
    return insight


async def delete_document_and_cascade(
    session: AsyncSession,
    candidate_id: UUID,
    document_id: UUID,
    s3_service: S3StorageService | None = None,
) -> None:
    """Delete a candidate's S3 object, document row, cascaded chunks, and bump index_version."""
    doc = await _get_candidate_document(session, candidate_id, document_id)
    s3 = s3_service or S3StorageService()

    if doc.s3_key:
        await s3.delete_object(doc.s3_key)

    await session.execute(
        delete(Chunk).where(
            Chunk.document_id == doc.id,
            Chunk.candidate_id == candidate_id,
        )
    )
    await session.delete(doc)
    await _bump_index_version(session, candidate_id)
    await session.commit()
