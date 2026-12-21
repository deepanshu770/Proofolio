"""Zero-login public recruiter endpoints for portfolios, RAG chat, and JD Fit analysis."""

from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import (
    SSE_RESPONSE_HEADERS,
    get_gemini_service,
    get_public_portfolio_service,
    get_redis_dependency,
    get_s3_service,
    rate_limit,
)
from app.core.s3_client import S3StorageService
from app.schemas.jd import JDFitRequest, JDFitResponse
from app.schemas.public import PublicChatRequest, PublicPortfolioResponse
from app.services.chat import stream_rag_chat_events
from app.services.gemini import GeminiService
from app.services.jd_analyzer import analyze_job_description
from app.services.public_portfolio_service import PublicPortfolioService

router = APIRouter(prefix="/api/public", tags=["public"])

chat_rate_limit = rate_limit("public_chat", limit=30, window_seconds=600)
jd_fit_rate_limit = rate_limit("public_jd_fit", limit=10, window_seconds=600)


@router.get("/u/{slug}", response_model=PublicPortfolioResponse)
async def get_public_portfolio(
    slug: str,
    portfolio_service: Annotated[PublicPortfolioService, Depends(get_public_portfolio_service)],
    s3: Annotated[S3StorageService, Depends(get_s3_service)],
) -> PublicPortfolioResponse:
    """Return published portfolio JSON, presigned PDF links (15-min TTL), and starter prompts."""
    return await portfolio_service.get_public_portfolio(slug, s3=s3)


@router.post(
    "/u/{slug}/chat",
    dependencies=[Depends(chat_rate_limit)],
)
async def public_rag_chat(
    slug: str,
    payload: PublicChatRequest,
    portfolio_service: Annotated[PublicPortfolioService, Depends(get_public_portfolio_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> StreamingResponse:
    """Stream citation-grounded Hybrid RAG SSE answers for a published portfolio."""
    candidate = await portfolio_service.get_published_candidate(slug)
    event_stream = stream_rag_chat_events(
        candidate_id=candidate.id,
        index_version=candidate.index_version,
        query=payload.query,
        scope=payload.scope,
        history=payload.history,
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
    portfolio_service: Annotated[PublicPortfolioService, Depends(get_public_portfolio_service)],
    gemini: Annotated[GeminiService, Depends(get_gemini_service)],
    redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
) -> JDFitResponse:
    """Run 3-step Agentic JD Fit & Gap Matrix analysis against a published portfolio."""
    candidate = await portfolio_service.get_published_candidate(slug)
    return await analyze_job_description(
        candidate_id=candidate.id,
        job_description=payload.job_description,
        gemini_service=gemini,
        index_version=candidate.index_version,
        redis_client=redis,
    )
