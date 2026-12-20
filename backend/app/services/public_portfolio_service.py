"""Application service for zero-login public recruiter portfolio retrieval."""

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.domain.ports import ObjectStoragePort
from app.models.candidate import Candidate
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.candidate_repo import CandidateRepository
from app.repositories.document_repo import DocumentRepository
from app.schemas.public import PublicDocumentItem, PublicPortfolioResponse

logger = get_logger(__name__)


def build_starter_prompts(candidate: Candidate) -> list[str]:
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
        prompts.append(f"What measurable impact did they deliver at {experience[0]['company']}?")

    prompts.append("What are their core backend, distributed systems, and AI skills?")
    prompts.append("Describe the hardest engineering bottleneck they solved and how.")
    return prompts[:4]


class PublicPortfolioService:
    """Serves published portfolios, presigned document links, and profile view logging."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active database session and domain repositories."""
        self._session = session
        self._candidates = CandidateRepository(session)
        self._documents = DocumentRepository(session)
        self._analytics = AnalyticsRepository(session)

    async def get_published_candidate(self, slug: str) -> Candidate:
        """Fetch a published candidate by slug or raise `NotFoundError`."""
        return await self._candidates.get_published_by_slug(slug)

    async def get_public_portfolio(
        self,
        slug: str,
        s3: ObjectStoragePort,
    ) -> PublicPortfolioResponse:
        """Return published portfolio JSON, presigned PDF links (15-min TTL), and starter prompts."""
        candidate = await self._candidates.get_published_by_slug(slug)
        docs = await self._documents.list_indexed_for_candidate(candidate.id)

        public_docs = [
            PublicDocumentItem(
                id=doc.id,
                source_type=doc.source_type,
                title=doc.title,
                linked_project_name=doc.linked_project_name,
                github_repo=doc.github_repo,
                source_url=doc.source_url,
                download_url=(
                    s3.generate_presigned_download_url(doc.s3_key, expires_in=900)
                    if doc.s3_key
                    else None
                ),
            )
            for doc in docs
        ]

        self._analytics.add_event(
            candidate_id=candidate.id,
            event_type="profile_view",
            was_answered=True,
        )
        try:
            await self._session.commit()
        except SQLAlchemyError as exc:
            await self._session.rollback()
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
            starter_prompts=build_starter_prompts(candidate),
        )
