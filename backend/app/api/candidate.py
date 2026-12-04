import uuid
from typing import Annotated
from uuid import UUID

import redis.asyncio as aioredis
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import Integer, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedCandidate, get_current_candidate, get_redis_dependency
from app.core.database import get_db
from app.core.logging import get_logger, get_request_context
from app.core.s3_client import S3StorageService
from app.core.security import SecurityError, decrypt_token
from app.models.analytics_event import AnalyticsEvent
from app.models.candidate import Candidate
from app.models.career_insight import CareerInsight
from app.models.document import Document
from app.schemas.analytics import CandidateAnalyticsResponse, GapQueryItem, TopQueryItem
from app.schemas.candidate import (
    CandidateMeResponse,
    CandidateProfileUpdateRequest,
    CareerInsightCreateRequest,
    CareerInsightResponse,
    DocumentQueuedResponse,
    DocumentResponse,
    GitHubRepoItem,
    GitHubSyncReposRequest,
    GitHubSyncReposResponse,
    PDFSourceType,
)
from app.schemas.public import PublicChatRequest
from app.services.chat import stream_rag_chat_events
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncError, GitHubSyncService, validate_repo_full_name
from app.services.ingestion import (
    ResumeAlreadyParsingError,
    assert_no_active_resume_parse,
    delete_document_and_cascade,
    index_career_insight,
    ingest_github_repo_document,
    ingest_pdf_document,
    ingest_resume_document,
    replace_previous_resumes_and_queue,
)
from app.services.parser import PDFValidationError, validate_pdf_bytes

logger = get_logger(__name__)

router = APIRouter(prefix="/api/candidate", tags=["candidate"])


def get_s3_service() -> S3StorageService:
    """Dependency factory for S3StorageService."""
    return S3StorageService()


def get_gemini_service() -> GeminiService:
    """Dependency factory for GeminiService."""
    return GeminiService()


def get_github_service() -> GitHubSyncService:
    """Dependency factory for GitHubSyncService."""
    return GitHubSyncService()


async def _load_candidate(db: AsyncSession, candidate_id: UUID) -> Candidate:
    result = await db.execute(select(Candidate).where(Candidate.id == candidate_id))
    candidate = result.scalar_one_or_none()
    if candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
    return candidate


@router.get("/me", response_model=CandidateMeResponse)
async def get_me(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateMeResponse:
    """Return authenticated candidate profile, slug, publish status, and document counts."""
    candidate = await _load_candidate(db, current.candidate_id)

    counts_stmt = (
        select(Document.source_type, func.count(Document.id))
        .where(Document.candidate_id == current.candidate_id)
        .group_by(Document.source_type)
    )
    rows = (await db.execute(counts_stmt)).all()
    document_counts = {str(source_type): int(count) for source_type, count in rows}

    return CandidateMeResponse(
        candidate_id=candidate.id,
        github_id=candidate.github_id,
        github_username=candidate.github_username,
        email=candidate.email,
        slug=candidate.slug,
        is_published=candidate.is_published,
        profile_json=candidate.profile_json,
        index_version=candidate.index_version,
        document_counts=document_counts,
    )


@router.put("/profile", response_model=CandidateMeResponse)
async def update_profile(
    payload: CandidateProfileUpdateRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateMeResponse:
    """Update candidate profile_json, slug, or publication status."""
    candidate = await _load_candidate(db, current.candidate_id)

    if payload.slug is not None and payload.slug != candidate.slug:
        conflict = await db.execute(
            select(Candidate.id).where(
                Candidate.slug == payload.slug,
                Candidate.id != current.candidate_id,
            )
        )
        if conflict.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This portfolio slug is already taken.",
            )
        candidate.slug = payload.slug

    if payload.profile_json is not None:
        candidate.profile_json = payload.profile_json.model_dump()

    if payload.is_published is not None:
        candidate.is_published = payload.is_published

    await db.commit()
    await db.refresh(candidate)

    counts_stmt = (
        select(Document.source_type, func.count(Document.id))
        .where(Document.candidate_id == current.candidate_id)
        .group_by(Document.source_type)
    )
    rows = (await db.execute(counts_stmt)).all()
    document_counts = {str(source_type): int(count) for source_type, count in rows}

    return CandidateMeResponse(
        candidate_id=candidate.id,
        github_id=candidate.github_id,
        github_username=candidate.github_username,
        email=candidate.email,
        slug=candidate.slug,
        is_published=candidate.is_published,
        profile_json=candidate.profile_json,
        index_version=candidate.index_version,
        document_counts=document_counts,
    )


@router.post(
    "/documents/resume",
    response_model=DocumentQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_resume_pdf(
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    file: Annotated[UploadFile, File()],
) -> DocumentQueuedResponse:
    """Upload a Resume PDF to S3 and queue structured extraction + chunk embedding."""
    file_bytes = await file.read()
    try:
        validate_pdf_bytes(
            file_bytes,
            content_type=file.content_type,
            filename=file.filename,
        )
    except PDFValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        await assert_no_active_resume_parse(db, current.candidate_id)
    except ResumeAlreadyParsingError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    doc_id = uuid.uuid4()
    s3_key = f"candidates/{current.candidate_id}/resume/{doc_id}.pdf"
    title = (file.filename or "Resume.pdf")[:255]

    await s3.upload_bytes(s3_key, file_bytes, content_type="application/pdf")

    try:
        old_s3_keys = await replace_previous_resumes_and_queue(
            session=db,
            candidate_id=current.candidate_id,
            new_doc_id=doc_id,
            new_s3_key=s3_key,
            title=title,
        )
    except ResumeAlreadyParsingError as exc:
        try:
            await s3.delete_object(s3_key)
        except (BotoCoreError, ClientError):
            pass
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    for old_key in old_s3_keys:
        if old_key != s3_key:
            try:
                await s3.delete_object(old_key)
            except (BotoCoreError, ClientError) as exc:
                logger.warning("old_resume_s3_cleanup_failed", s3_key=old_key, error=str(exc))

    background_tasks.add_task(
        ingest_resume_document,
        candidate_id=current.candidate_id,
        document_id=doc_id,
        s3_key=s3_key,
        content_type=file.content_type,
        filename=file.filename,
        gemini_service=gemini,
        s3_service=s3,
        request_id=get_request_context().get("request_id"),
    )

    return DocumentQueuedResponse(
        document_id=doc_id,
        status="queued",
        title=title,
        source_type="resume",
    )


@router.post(
    "/documents/pdf",
    response_model=DocumentQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_supporting_pdf(
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    source_type: Annotated[PDFSourceType, Form()],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    file: Annotated[UploadFile, File()],
    linked_project_name: Annotated[str | None, Form(max_length=255)] = None,
) -> DocumentQueuedResponse:
    """Upload a research paper, project report, or architecture PDF to S3 and queue ingestion."""
    file_bytes = await file.read()
    try:
        validate_pdf_bytes(
            file_bytes,
            content_type=file.content_type,
            filename=file.filename,
        )
    except PDFValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    clean_title = title.strip()[:255]
    if not clean_title:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Document title cannot be blank.",
        )

    doc_id = uuid.uuid4()
    s3_key = f"candidates/{current.candidate_id}/{source_type}/{doc_id}.pdf"
    linked_project = (linked_project_name or "").strip()[:255] or None

    await s3.upload_bytes(s3_key, file_bytes, content_type="application/pdf")

    document = Document(
        id=doc_id,
        candidate_id=current.candidate_id,
        source_type=source_type,
        title=clean_title,
        s3_key=s3_key,
        linked_project_name=linked_project,
        status="queued",
    )
    db.add(document)
    await db.commit()

    background_tasks.add_task(
        ingest_pdf_document,
        candidate_id=current.candidate_id,
        document_id=doc_id,
        source_type=source_type,
        title=clean_title,
        s3_key=s3_key,
        content_type=file.content_type,
        filename=file.filename,
        gemini_service=gemini,
        s3_service=s3,
        request_id=get_request_context().get("request_id"),
    )

    return DocumentQueuedResponse(
        document_id=doc_id,
        status="queued",
        title=clean_title,
        source_type=source_type,
    )


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[DocumentResponse]:
    """List all candidate documents with ingestion status and injection_flags."""
    stmt = (
        select(Document)
        .where(Document.candidate_id == current.candidate_id)
        .order_by(Document.created_at.desc())
    )
    docs = (await db.execute(stmt)).scalars().all()
    return [
        DocumentResponse(
            id=d.id,
            source_type=d.source_type,
            title=d.title,
            s3_key=d.s3_key,
            source_url=d.source_url,
            linked_project_name=d.linked_project_name,
            github_repo=d.github_repo,
            github_commit_sha=d.github_commit_sha,
            status=d.status,
            injection_flags=d.injection_flags,
            error_message=d.error_message,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d in docs
    ]


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: UUID,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> None:
    """Delete a candidate document, its S3 object, cascaded chunks, and bump index_version."""
    try:
        await delete_document_and_cascade(
            session=db,
            candidate_id=current.candidate_id,
            document_id=doc_id,
            s3_service=s3,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/github/repos", response_model=list[GitHubRepoItem])
async def list_github_repos(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    github: Annotated[GitHubSyncService, Depends(get_github_service)],
) -> list[GitHubRepoItem]:
    """List candidate's GitHub repositories using their encrypted OAuth token."""
    candidate = await _load_candidate(db, current.candidate_id)
    if not candidate.encrypted_github_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No GitHub OAuth token stored for this candidate.",
        )

    try:
        access_token = decrypt_token(candidate.encrypted_github_token)
        return await github.list_repos(access_token)
    except (SecurityError, GitHubSyncError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post(
    "/github/sync",
    response_model=GitHubSyncReposResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def sync_github_repos(
    payload: GitHubSyncReposRequest,
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    github: Annotated[GitHubSyncService, Depends(get_github_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
) -> GitHubSyncReposResponse:
    """Queue Markdown ingestion for selected GitHub repos, skipping unchanged SHAs."""
    candidate = await _load_candidate(db, current.candidate_id)
    if not candidate.encrypted_github_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No GitHub OAuth token stored for this candidate.",
        )

    try:
        access_token = decrypt_token(candidate.encrypted_github_token)
    except SecurityError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    queued_documents: list[DocumentQueuedResponse] = []
    skipped_repos: list[str] = []

    for raw_repo in payload.repos:
        try:
            repo_name = validate_repo_full_name(raw_repo)
            _branch, html_url, latest_sha = await github.get_repo_head(access_token, repo_name)
        except GitHubSyncError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

        existing_stmt = select(Document).where(
            Document.candidate_id == current.candidate_id,
            Document.source_type == "github_markdown",
            Document.github_repo == repo_name,
        )
        existing_doc = (await db.execute(existing_stmt)).scalar_one_or_none()

        if (
            existing_doc is not None
            and existing_doc.status == "indexed"
            and existing_doc.github_commit_sha == latest_sha
            and not payload.force
        ):
            skipped_repos.append(repo_name)
            continue

        if existing_doc is None:
            doc = Document(
                id=uuid.uuid4(),
                candidate_id=current.candidate_id,
                source_type="github_markdown",
                title=repo_name,
                github_repo=repo_name,
                github_commit_sha=latest_sha,
                source_url=html_url,
                status="queued",
            )
            db.add(doc)
        else:
            doc = existing_doc
            doc.github_commit_sha = latest_sha
            doc.source_url = html_url
            doc.status = "queued"
            doc.error_message = None

        await db.commit()
        await db.refresh(doc)

        background_tasks.add_task(
            ingest_github_repo_document,
            candidate_id=current.candidate_id,
            document_id=doc.id,
            repo_full_name=repo_name,
            encrypted_github_token=candidate.encrypted_github_token,
            gemini_service=gemini,
            github_service=github,
            request_id=get_request_context().get("request_id"),
        )

        queued_documents.append(
            DocumentQueuedResponse(
                document_id=doc.id,
                status="queued",
                title=doc.title,
                source_type="github_markdown",
            )
        )

    return GitHubSyncReposResponse(
        queued_documents=queued_documents,
        skipped_repos=skipped_repos,
    )


@router.get("/insights", response_model=list[CareerInsightResponse])
async def list_insights(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CareerInsightResponse]:
    """List candidate's career insights."""
    stmt = (
        select(CareerInsight)
        .where(CareerInsight.candidate_id == current.candidate_id)
        .order_by(CareerInsight.updated_at.desc())
    )
    insights = (await db.execute(stmt)).scalars().all()
    return [
        CareerInsightResponse(
            id=item.id,
            document_id=item.document_id,
            category=item.category,
            question_prompt=item.question_prompt,
            answer_text=item.answer_text,
            updated_at=item.updated_at,
        )
        for item in insights
    ]


@router.post(
    "/insights",
    response_model=CareerInsightResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_insight(
    payload: CareerInsightCreateRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
) -> CareerInsightResponse:
    """Create a Career Insight and immediately sanitize, embed, and index it."""
    insight = CareerInsight(
        candidate_id=current.candidate_id,
        category=payload.category,
        question_prompt=payload.question_prompt.strip(),
        answer_text=payload.answer_text.strip(),
    )
    db.add(insight)
    await db.flush()

    indexed = await index_career_insight(
        session=db,
        candidate_id=current.candidate_id,
        insight=insight,
        gemini_service=gemini,
    )
    return CareerInsightResponse(
        id=indexed.id,
        document_id=indexed.document_id,
        category=indexed.category,
        question_prompt=indexed.question_prompt,
        answer_text=indexed.answer_text,
        updated_at=indexed.updated_at,
    )


@router.delete("/insights/{insight_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_insight(
    insight_id: UUID,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> None:
    """Delete a Career Insight and cascade removal of its indexed document/chunks."""
    result = await db.execute(
        select(CareerInsight).where(
            CareerInsight.id == insight_id,
            CareerInsight.candidate_id == current.candidate_id,
        )
    )
    insight = result.scalar_one_or_none()
    if insight is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Career insight not found.",
        )

    linked_doc_id = insight.document_id
    await db.delete(insight)
    await db.commit()

    if linked_doc_id is not None:
        try:
            await delete_document_and_cascade(
                session=db,
                candidate_id=current.candidate_id,
                document_id=linked_doc_id,
                s3_service=s3,
            )
        except LookupError:
            pass


@router.get("/analytics", response_model=CandidateAnalyticsResponse)
async def get_analytics(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateAnalyticsResponse:
    """Return recruiter views, query counts, gap refusals, cache hit rate, and latency percentiles."""
    cid = current.candidate_id

    summary_stmt = select(
        func.count().filter(AnalyticsEvent.event_type == "profile_view").label("profile_views"),
        func.count()
        .filter(AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal"]))
        .label("total_chat_queries"),
        func.count().filter(AnalyticsEvent.event_type == "chat_refusal").label("refusal_count"),
        func.count().filter(AnalyticsEvent.event_type == "jd_analysis").label("jd_analyses"),
        func.coalesce(
            func.sum(
                case(
                    (
                        AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal"])
                        & AnalyticsEvent.cache_hit.is_(True),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ).label("cache_hits"),
        func.percentile_cont(0.5)
        .within_group(AnalyticsEvent.latency_ms)
        .filter(
            AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal", "jd_analysis"]),
            AnalyticsEvent.latency_ms.is_not(None),
        )
        .label("p50_latency_ms"),
        func.percentile_cont(0.95)
        .within_group(AnalyticsEvent.latency_ms)
        .filter(
            AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal", "jd_analysis"]),
            AnalyticsEvent.latency_ms.is_not(None),
        )
        .label("p95_latency_ms"),
    ).where(AnalyticsEvent.candidate_id == cid)

    summary = (await db.execute(summary_stmt)).mappings().one()

    total_chat = int(summary["total_chat_queries"] or 0)
    cache_hits = int(summary["cache_hits"] or 0)
    cache_hit_rate = round(cache_hits / total_chat, 4) if total_chat > 0 else 0.0

    top_stmt = (
        select(
            AnalyticsEvent.query_text,
            func.count().label("count"),
            func.coalesce(
                func.sum(func.cast(AnalyticsEvent.was_answered, Integer)),
                0,
            ).label("answered_count"),
        )
        .where(
            AnalyticsEvent.candidate_id == cid,
            AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal"]),
            AnalyticsEvent.query_text.is_not(None),
        )
        .group_by(AnalyticsEvent.query_text)
        .order_by(func.count().desc())
        .limit(10)
    )
    top_rows = (await db.execute(top_stmt)).mappings().all()

    gaps_stmt = (
        select(
            AnalyticsEvent.query_text,
            func.count().label("count"),
            func.max(AnalyticsEvent.created_at).label("last_seen"),
        )
        .where(
            AnalyticsEvent.candidate_id == cid,
            AnalyticsEvent.event_type == "chat_refusal",
            AnalyticsEvent.query_text.is_not(None),
        )
        .group_by(AnalyticsEvent.query_text)
        .order_by(func.count().desc(), func.max(AnalyticsEvent.created_at).desc())
        .limit(10)
    )
    gap_rows = (await db.execute(gaps_stmt)).mappings().all()

    return CandidateAnalyticsResponse(
        profile_views=int(summary["profile_views"] or 0),
        total_chat_queries=total_chat,
        refusal_count=int(summary["refusal_count"] or 0),
        jd_analyses=int(summary["jd_analyses"] or 0),
        cache_hit_rate=cache_hit_rate,
        p50_latency_ms=(
            round(float(summary["p50_latency_ms"]), 2)
            if summary["p50_latency_ms"] is not None
            else None
        ),
        p95_latency_ms=(
            round(float(summary["p95_latency_ms"]), 2)
            if summary["p95_latency_ms"] is not None
            else None
        ),
        top_queries=[
            TopQueryItem(
                query_text=str(row["query_text"]),
                count=int(row["count"]),
                answered_count=int(row["answered_count"] or 0),
            )
            for row in top_rows
        ],
        unanswered_queries=[
            GapQueryItem(
                query_text=str(row["query_text"]),
                count=int(row["count"]),
                last_seen=row["last_seen"],
            )
            for row in gap_rows
        ],
    )


@router.post("/sandbox/chat")
async def sandbox_rag_chat(
    payload: PublicChatRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    db: Annotated[AsyncSession, Depends(get_db)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> StreamingResponse:
    """Private candidate RAG tester that works even when portfolio is in Draft mode."""
    candidate = await _load_candidate(db, current.candidate_id)
    event_stream = stream_rag_chat_events(
        candidate_id=candidate.id,
        index_version=candidate.index_version,
        query=payload.query,
        scope=payload.scope,
        gemini_service=gemini,
        redis_client=redis,
        log_analytics=False,
    )
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
