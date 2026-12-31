"""Authenticated candidate dashboard routes for profile, documents, GitHub, insights, and analytics."""

from typing import Annotated
from uuid import UUID

import redis.asyncio as aioredis
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse

from app.api.deps import (
    SSE_RESPONSE_HEADERS,
    AuthenticatedCandidate,
    get_candidate_service,
    get_current_candidate,
    get_document_service,
    get_gemini_service,
    get_github_service,
    get_redis_dependency,
    get_s3_service,
)
from app.core.logging import get_request_context
from app.core.s3_client import S3StorageService
from app.schemas.analytics import CandidateAnalyticsResponse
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
from app.services.candidate_service import CandidateService
from app.services.chat import stream_rag_chat_events
from app.services.document_service import DocumentService
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncService
from app.services.ingestion import (
    ingest_github_repo_document,
    ingest_pdf_document,
    ingest_resume_document,
)
from app.services.parser import MAX_PDF_SIZE_BYTES, PDFValidationError

__all__ = [
    "get_gemini_service",
    "get_github_service",
    "get_s3_service",
    "router",
]

router = APIRouter(prefix="/api/candidate", tags=["candidate"])

_UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MiB


async def _read_upload_bounded(file: UploadFile, max_bytes: int = MAX_PDF_SIZE_BYTES) -> bytes:
    """Stream an uploaded file in bounded chunks to prevent unbounded RAM buffering."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise PDFValidationError("PDF exceeds maximum allowed size of 15 MB.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/me", response_model=CandidateMeResponse)
async def get_me(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    candidate_service: Annotated[CandidateService, Depends(get_candidate_service)],
) -> CandidateMeResponse:
    """Return authenticated candidate profile, slug, publish status, and document counts."""
    return await candidate_service.get_me(current.candidate_id)


@router.put("/profile", response_model=CandidateMeResponse)
async def update_profile(
    payload: CandidateProfileUpdateRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    candidate_service: Annotated[CandidateService, Depends(get_candidate_service)],
) -> CandidateMeResponse:
    """Update candidate `profile_json`, `slug`, or publication status."""
    return await candidate_service.update_profile(current.candidate_id, payload)


@router.post(
    "/documents/resume",
    response_model=DocumentQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_resume_pdf(
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    file: Annotated[UploadFile, File()],
) -> DocumentQueuedResponse:
    """Upload a Resume PDF to S3 and queue structured extraction and chunk embedding."""
    file_bytes = await _read_upload_bounded(file)
    queued, s3_key = await document_service.queue_resume_upload(
        candidate_id=current.candidate_id,
        file_bytes=file_bytes,
        content_type=file.content_type,
        filename=file.filename,
        s3=s3,
    )

    background_tasks.add_task(
        ingest_resume_document,
        candidate_id=current.candidate_id,
        document_id=queued.document_id,
        s3_key=s3_key,
        content_type=file.content_type,
        filename=file.filename,
        gemini_service=gemini,
        s3_service=s3,
        request_id=get_request_context().get("request_id"),
    )
    return queued


@router.post(
    "/documents/pdf",
    response_model=DocumentQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_supporting_pdf(
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    source_type: Annotated[PDFSourceType, Form()],
    title: Annotated[str, Form(min_length=1, max_length=255)],
    file: Annotated[UploadFile, File()],
    linked_project_name: Annotated[str | None, Form(max_length=255)] = None,
) -> DocumentQueuedResponse:
    """Upload a research paper, project report, or architecture PDF to S3 and queue ingestion."""
    file_bytes = await _read_upload_bounded(file)
    queued, s3_key, clean_title = await document_service.queue_supporting_pdf_upload(
        candidate_id=current.candidate_id,
        source_type=source_type,
        title=title,
        linked_project_name=linked_project_name,
        file_bytes=file_bytes,
        content_type=file.content_type,
        filename=file.filename,
        s3=s3,
    )

    background_tasks.add_task(
        ingest_pdf_document,
        candidate_id=current.candidate_id,
        document_id=queued.document_id,
        source_type=source_type,
        title=clean_title,
        s3_key=s3_key,
        content_type=file.content_type,
        filename=file.filename,
        gemini_service=gemini,
        s3_service=s3,
        request_id=get_request_context().get("request_id"),
    )
    return queued


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> list[DocumentResponse]:
    """List all candidate documents with ingestion status and injection_flags."""
    return await document_service.list_documents(current.candidate_id)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: UUID,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> None:
    """Delete a candidate document, its S3 object, cascaded chunks, and bump index_version."""
    await document_service.delete_document(
        candidate_id=current.candidate_id,
        document_id=doc_id,
        s3=s3,
    )


@router.get("/github/repos", response_model=list[GitHubRepoItem])
async def list_github_repos(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    github: Annotated[GitHubSyncService, Depends(get_github_service)],
) -> list[GitHubRepoItem]:
    """List candidate's GitHub repositories using their encrypted OAuth token."""
    return await document_service.list_github_repos(
        candidate_id=current.candidate_id,
        github=github,
    )


@router.post(
    "/github/sync",
    response_model=GitHubSyncReposResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def sync_github_repos(
    payload: GitHubSyncReposRequest,
    background_tasks: BackgroundTasks,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    github: Annotated[GitHubSyncService, Depends(get_github_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
) -> GitHubSyncReposResponse:
    """Queue Markdown ingestion for selected GitHub repos, skipping unchanged SHAs."""
    response, queued_items = await document_service.prepare_github_repo_sync(
        candidate_id=current.candidate_id,
        payload=payload,
        github=github,
    )

    request_id = get_request_context().get("request_id")
    for item in queued_items:
        background_tasks.add_task(
            ingest_github_repo_document,
            candidate_id=current.candidate_id,
            document_id=item.document_id,
            repo_full_name=item.repo_name,
            encrypted_github_token=item.encrypted_github_token,
            gemini_service=gemini,
            github_service=github,
            request_id=request_id,
        )

    return response


@router.get("/insights", response_model=list[CareerInsightResponse])
async def list_insights(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> list[CareerInsightResponse]:
    """List candidate's career insights."""
    return await document_service.list_insights(current.candidate_id)


@router.post(
    "/insights",
    response_model=CareerInsightResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_insight(
    payload: CareerInsightCreateRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
) -> CareerInsightResponse:
    """Create a Career Insight and immediately sanitize, embed, and index it."""
    return await document_service.create_insight(
        candidate_id=current.candidate_id,
        payload=payload,
        gemini=gemini,
    )


@router.delete("/insights/{insight_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_insight(
    insight_id: UUID,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> None:
    """Delete a Career Insight and cascade removal of its indexed document/chunks."""
    await document_service.delete_insight(
        candidate_id=current.candidate_id,
        insight_id=insight_id,
        s3=s3,
    )


@router.get("/analytics", response_model=CandidateAnalyticsResponse)
async def get_analytics(
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    candidate_service: Annotated[CandidateService, Depends(get_candidate_service)],
) -> CandidateAnalyticsResponse:
    """Return recruiter views, query counts, gap refusals, cache hit rate, and latency percentiles."""
    return await candidate_service.get_analytics(current.candidate_id)


@router.post("/sandbox/chat")
async def sandbox_rag_chat(
    payload: PublicChatRequest,
    current: Annotated[AuthenticatedCandidate, Depends(get_current_candidate)],
    candidate_service: Annotated[CandidateService, Depends(get_candidate_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> StreamingResponse:
    """Private candidate RAG tester that works even when portfolio is in Draft mode."""
    candidate = await candidate_service.get_candidate(current.candidate_id)
    event_stream = stream_rag_chat_events(
        candidate_id=candidate.id,
        index_version=candidate.index_version,
        query=payload.query,
        scope=payload.scope,
        history=payload.history,
        gemini_service=gemini,
        redis_client=redis,
        log_analytics=False,
    )
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers=SSE_RESPONSE_HEADERS,
    )
