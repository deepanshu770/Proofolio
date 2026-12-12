"""Repository for `AnalyticsEvent` recording and recruiter telemetry aggregations."""

from typing import Any
from uuid import UUID

from sqlalchemy import Integer, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.analytics_event import AnalyticsEvent
from app.schemas.analytics import GapQueryItem, TopQueryItem


class AnalyticsRepository:
    """Encapsulates analytics event writes and dashboard SQL aggregate queries."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active `AsyncSession`."""
        self._session = session

    def add_event(
        self,
        *,
        candidate_id: UUID,
        event_type: str,
        query_text: str | None = None,
        was_answered: bool | None = None,
        latency_ms: int | None = None,
        cache_hit: bool = False,
    ) -> AnalyticsEvent:
        """Stage a new `AnalyticsEvent` row on the current session."""
        event = AnalyticsEvent(
            candidate_id=candidate_id,
            event_type=event_type,
            query_text=query_text,
            was_answered=was_answered,
            latency_ms=latency_ms,
            cache_hit=cache_hit,
        )
        self._session.add(event)
        return event

    async def fetch_summary(self, candidate_id: UUID) -> dict[str, Any]:
        """Query aggregate counts, cache hits, and latency percentiles for `candidate_id`."""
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
        ).where(AnalyticsEvent.candidate_id == candidate_id)
        return dict((await self._session.execute(summary_stmt)).mappings().one())

    async def fetch_top_queries(self, candidate_id: UUID, limit: int = 10) -> list[TopQueryItem]:
        """Return the most frequent recruiter chat queries for `candidate_id`."""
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
                AnalyticsEvent.candidate_id == candidate_id,
                AnalyticsEvent.event_type.in_(["chat_query", "chat_refusal"]),
                AnalyticsEvent.query_text.is_not(None),
            )
            .group_by(AnalyticsEvent.query_text)
            .order_by(func.count().desc())
            .limit(limit)
        )
        rows = (await self._session.execute(top_stmt)).mappings().all()
        return [
            TopQueryItem(
                query_text=str(row["query_text"]),
                count=int(row["count"]),
                answered_count=int(row["answered_count"] or 0),
            )
            for row in rows
        ]

    async def fetch_gap_queries(self, candidate_id: UUID, limit: int = 10) -> list[GapQueryItem]:
        """Return unanswered/refused recruiter queries revealing portfolio evidence gaps."""
        gaps_stmt = (
            select(
                AnalyticsEvent.query_text,
                func.count().label("count"),
                func.max(AnalyticsEvent.created_at).label("last_seen"),
            )
            .where(
                AnalyticsEvent.candidate_id == candidate_id,
                AnalyticsEvent.event_type == "chat_refusal",
                AnalyticsEvent.query_text.is_not(None),
            )
            .group_by(AnalyticsEvent.query_text)
            .order_by(func.count().desc(), func.max(AnalyticsEvent.created_at).desc())
            .limit(limit)
        )
        rows = (await self._session.execute(gaps_stmt)).mappings().all()
        return [
            GapQueryItem(
                query_text=str(row["query_text"]),
                count=int(row["count"]),
                last_seen=row["last_seen"],
            )
            for row in rows
        ]
