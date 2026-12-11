"""Pydantic response schemas for candidate analytics and query gap summaries."""

from datetime import datetime

from pydantic import BaseModel, Field


class TopQueryItem(BaseModel):
    """Aggregated recruiter chat query summary."""

    query_text: str
    count: int
    answered_count: int


class GapQueryItem(BaseModel):
    """Unanswered or refused recruiter query revealing portfolio evidence gaps."""

    query_text: str
    count: int
    last_seen: datetime


class CandidateAnalyticsResponse(BaseModel):
    """Recruiter telemetry summary returned by GET /api/candidate/analytics."""

    profile_views: int
    total_chat_queries: int
    refusal_count: int
    jd_analyses: int
    cache_hit_rate: float
    p50_latency_ms: float | None = None
    p95_latency_ms: float | None = None
    top_queries: list[TopQueryItem] = Field(default_factory=list)
    unanswered_queries: list[GapQueryItem] = Field(default_factory=list)
