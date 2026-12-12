"""Repository for candidate `CareerInsight` CRUD queries."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.career_insight import CareerInsight


class CareerInsightRepository:
    """Encapsulates tenant-isolated `CareerInsight` persistence queries."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active `AsyncSession`."""
        self._session = session

    async def list_for_candidate(self, candidate_id: UUID) -> list[CareerInsight]:
        """List all career insights for `candidate_id` ordered by most recently updated."""
        stmt = (
            select(CareerInsight)
            .where(CareerInsight.candidate_id == candidate_id)
            .order_by(CareerInsight.updated_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_for_candidate(self, candidate_id: UUID, insight_id: UUID) -> CareerInsight:
        """Fetch a candidate-owned `CareerInsight` or raise `NotFoundError`."""
        result = await self._session.execute(
            select(CareerInsight).where(
                CareerInsight.id == insight_id,
                CareerInsight.candidate_id == candidate_id,
            )
        )
        insight = result.scalar_one_or_none()
        if insight is None:
            raise NotFoundError("Career insight not found.")
        return insight
