"""Application service for authenticated candidate profile and recruiter analytics."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.candidate import Candidate
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.document_repo import DocumentRepository
from app.schemas.analytics import CandidateAnalyticsResponse
from app.schemas.candidate import CandidateMeResponse, CandidateProfileUpdateRequest


def _to_candidate_me_response(
    candidate: Candidate,
    document_counts: dict[str, int],
) -> CandidateMeResponse:
    """Serialize a `Candidate` ORM instance and document counts into `CandidateMeResponse`."""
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


class CandidateService:
    """Orchestrates candidate profile reads/updates and analytics dashboard queries."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active database session and domain repositories."""
        self._session = session
        self._candidates = CandidateRepository(session)
        self._documents = DocumentRepository(session)
        self._analytics = AnalyticsRepository(session)

    async def get_candidate(self, candidate_id: UUID) -> Candidate:
        """Load the candidate row by ID or raise `NotFoundError`."""
        return await self._candidates.get_by_id(candidate_id)

    async def get_me(self, candidate_id: UUID) -> CandidateMeResponse:
        """Return candidate profile overview with document counts by source type."""
        candidate = await self._candidates.get_by_id(candidate_id)
        document_counts = await self._documents.count_by_source_type(candidate_id)
        return _to_candidate_me_response(candidate, document_counts)

    async def update_profile(
        self,
        candidate_id: UUID,
        payload: CandidateProfileUpdateRequest,
    ) -> CandidateMeResponse:
        """Update candidate `profile_json`, `slug`, or publication status."""
        candidate = await self._candidates.get_by_id(candidate_id)

        if payload.slug is not None and payload.slug != candidate.slug:
            if await self._candidates.is_slug_taken(
                payload.slug,
                exclude_candidate_id=candidate_id,
            ):
                raise ConflictError("This portfolio slug is already taken.")
            candidate.slug = payload.slug

        if payload.profile_json is not None:
            candidate.profile_json = payload.profile_json.model_dump()

        if payload.is_published is not None:
            candidate.is_published = payload.is_published

        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("This portfolio slug is already taken.") from exc
        await self._session.refresh(candidate)

        document_counts = await self._documents.count_by_source_type(candidate_id)
        return _to_candidate_me_response(candidate, document_counts)

    async def get_analytics(self, candidate_id: UUID) -> CandidateAnalyticsResponse:
        """Assemble recruiter views, query counts, gap refusals, cache hit rate, and latency."""
        summary = await self._analytics.fetch_summary(candidate_id)
        total_chat = int(summary["total_chat_queries"] or 0)
        cache_hits = int(summary["cache_hits"] or 0)
        cache_hit_rate = round(cache_hits / total_chat, 4) if total_chat > 0 else 0.0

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
            top_queries=await self._analytics.fetch_top_queries(candidate_id),
            unanswered_queries=await self._analytics.fetch_gap_queries(candidate_id),
        )
