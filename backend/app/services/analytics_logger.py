"""Shared fail-open async analytics event recorder for recruiter and RAG telemetry."""

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.logging import get_logger
from app.repositories.analytics_repo import AnalyticsRepository

logger = get_logger(__name__)

SessionFactory = Callable[[], AbstractAsyncContextManager[AsyncSession]]


class AnalyticsRecorder:
    """Persists non-critical `AnalyticsEvent` rows without failing caller requests."""

    def __init__(self, session_factory: SessionFactory | None = None) -> None:
        """Initialize with an optional async session factory (defaults to `AsyncSessionLocal`)."""
        self._session_factory = session_factory or AsyncSessionLocal

    async def record(
        self,
        *,
        candidate_id: UUID,
        event_type: str,
        query_text: str | None = None,
        was_answered: bool | None = None,
        latency_ms: int | None = None,
        cache_hit: bool = False,
    ) -> None:
        """Best-effort write of an `AnalyticsEvent` row in an isolated transaction."""
        try:
            async with self._session_factory() as session:
                AnalyticsRepository(session).add_event(
                    candidate_id=candidate_id,
                    event_type=event_type,
                    query_text=query_text,
                    was_answered=was_answered,
                    latency_ms=latency_ms,
                    cache_hit=cache_hit,
                )
                await session.commit()
        except SQLAlchemyError as exc:
            logger.warning(
                "analytics_event_write_failed",
                candidate_id=str(candidate_id),
                event_type=event_type,
                error=str(exc),
            )
