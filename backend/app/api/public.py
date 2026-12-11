"""Zero-login public recruiter endpoints for portfolios, RAG chat, and JD Fit analysis."""

from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.candidate import get_gemini_service, get_s3_service
from app.api.deps import SSE_RESPONSE_HEADERS, get_redis_dependency, rate_limit
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.logging import get_logger
from app.core.s3_client import S3StorageService
from app.models.analytics_event import AnalyticsEvent
from app.models.candidate import Candidate
from app.models.document import Document
from app.schemas.jd import JDFitRequest, JDFitResponse
from app.schemas.public import PublicChatRequest, PublicDocumentItem, PublicPortfolioResponse
from app.services.chat import stream_rag_chat_events
from app.services.gemini import GeminiService
from app.services.jd_analyzer import analyze_job_description

logger = get_logger(__name__)
router = APIRouter(prefix="/api/public", tags=["public"])

chat_rate_limit = rate_limit("public_chat", limit=30, window_seconds=600)
jd_fit_rate_limit = rate_limit("public_jd_fit", limit=10, window_seconds=600)


async def _get_published_candidate(db: AsyncSession, slug: str) -> Candidate:
    """Fetch a published candidate by slug or raise `NotFoundError`."""
    stmt = select(Candidate).where(
        Candidate.slug == slug,
        Candidate.is_published.is_(True),
    )
    candidate = (await db.execute(stmt)).scalar_one_or_none()
    if candidate is None:
        raise NotFoundError("Published portfolio not found.")
    return candidate


def _build_starter_prompts(candidate: Candidate) -> list[str]:
    """Build up to 4 tailored recruiter starter questions from a candidate's profile."""
    profile = candidate.profile_json or {}
    prompts: list[str] = []

    projects = profile.get("projects") or []
    if projects and isinstance(projects[0], dict) and projects[0].get("name"):
        prompts.append(
            f"Walk me through the architecture and key tradeoffs of {projects[0]['name']}."
        )

    experience = profile.get("experience") or []
    if experience and isinstance(experience[0], dict) and experience[0].get("company"):
        prompts.append(
            f"What measurable impact did they deliver at {experience[0]['company']}?"
        )

    prompts.append("What are their core backend, distributed systems, and AI skills?")
    prompts.append("Describe the hardest engineering bottleneck they solved and how.")
    return prompts[:4]


@router.get("/u/{slug}", response_model=PublicPortfolioResponse)
async def get_public_portfolio(
    slug: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> PublicPortfolioResponse:
    """Return published portfolio JSON, presigned PDF links (15-min TTL), and starter prompts."""
    candidate = await _get_published_candidate(db, slug)

    docs_stmt = (
        select(Document)
        .where(
            Document.candidate_id == candidate.id,
            Document.status == "indexed",
        )
        .order_by(Document.created_at.desc())
    )
    docs = (await db.execute(docs_stmt)).scalars().all()

    public_docs: list[PublicDocumentItem] = []
    for doc in docs:
        download_url = (
            s3.generate_presigned_download_url(doc.s3_key, expires_in=900)
            if doc.s3_key
            else None
        )
        public_docs.append(
            PublicDocumentItem(
                id=doc.id,
                source_type=doc.source_type,
                title=doc.title,
                linked_project_name=doc.linked_project_name,
                github_repo=doc.github_repo,
                source_url=doc.source_url,
                download_url=download_url,
            )
        )

    db.add(
        AnalyticsEvent(
            candidate_id=candidate.id,
            event_type="profile_view",
            was_answered=True,
        )
    )
    try:
        await db.commit()
    except SQLAlchemyError as exc:
        await db.rollback()
        logger.warning(
            "profile_view_analytics_write_failed",
            candidate_id=str(candidate.id),
            error=str(exc),
        )

    return PublicPortfolioResponse(
        slug=candidate.slug,
        github_username=candidate.github_username,
        profile_json=candidate.profile_json,
        documents=public_docs,
        starter_prompts=_build_starter_prompts(candidate),
    )


@router.post(
    "/u/{slug}/chat",
    dependencies=[Depends(chat_rate_limit)],
)
async def public_rag_chat(
    slug: str,
    payload: PublicChatRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> StreamingResponse:
    """Stream citation-grounded Hybrid RAG SSE answers for a published portfolio."""
    candidate = await _get_published_candidate(db, slug)
    event_stream = stream_rag_chat_events(
        candidate_id=candidate.id,
        index_version=candidate.index_version,
        query=payload.query,
        scope=payload.scope,
        session_id=payload.session_id,
        gemini_service=gemini,
        redis_client=redis,
    )
    return StreamingResponse(
        event_stream,
        media_type="text/event-stream",
        headers=SSE_RESPONSE_HEADERS,
    )


@router.post(
    "/u/{slug}/jd-fit",
    response_model=JDFitResponse,
    dependencies=[Depends(jd_fit_rate_limit)],
)
async def public_jd_fit(
    slug: str,
    payload: JDFitRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> JDFitResponse:
    """Run 3-step Agentic JD Fit & Gap Matrix analysis against a published portfolio."""
    candidate = await _get_published_candidate(db, slug)
    return await analyze_job_description(
        candidate_id=candidate.id,
        job_description=payload.job_description,
        gemini_service=gemini,
        index_version=candidate.index_version,
        redis_client=redis,
    )
