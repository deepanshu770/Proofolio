"""Repository for `Candidate` persistence, slug allocation, and index versioning."""

import re
import secrets
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.candidate import Candidate

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9-]+")


def normalize_slug(username: str) -> str:
    """Derive a clean lowercase URL slug from a GitHub username."""
    cleaned = _SLUG_CLEAN_RE.sub("-", username.strip().lower()).strip("-")
    return cleaned[:90] or f"user-{secrets.token_hex(3)}"


class CandidateRepository:
    """Encapsulates all SQLAlchemy read/write operations on `Candidate` rows."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active `AsyncSession`."""
        self._session = session

    async def get_by_id(self, candidate_id: UUID) -> Candidate:
        """Fetch a candidate by primary key or raise `NotFoundError`."""
        result = await self._session.execute(select(Candidate).where(Candidate.id == candidate_id))
        candidate = result.scalar_one_or_none()
        if candidate is None:
            raise NotFoundError("Candidate not found.")
        return candidate

    async def get_published_by_slug(self, slug: str) -> Candidate:
        """Fetch a published candidate by public slug or raise `NotFoundError`."""
        stmt = select(Candidate).where(
            Candidate.slug == slug,
            Candidate.is_published.is_(True),
        )
        candidate = (await self._session.execute(stmt)).scalar_one_or_none()
        if candidate is None:
            raise NotFoundError("Published portfolio not found.")
        return candidate

    async def get_by_github_id(self, github_id: str) -> Candidate | None:
        """Return a candidate matching `github_id`, or `None` if not registered."""
        result = await self._session.execute(
            select(Candidate).where(Candidate.github_id == github_id)
        )
        return result.scalar_one_or_none()

    async def is_slug_taken(
        self,
        slug: str,
        *,
        exclude_candidate_id: UUID | None = None,
    ) -> bool:
        """Return True if another candidate already owns `slug`."""
        stmt = select(Candidate.id).where(Candidate.slug == slug)
        if exclude_candidate_id is not None:
            stmt = stmt.where(Candidate.id != exclude_candidate_id)
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def allocate_unique_slug(self, username: str) -> str:
        """Generate a unique URL slug derived from `username` with collision retries."""
        base = normalize_slug(username)
        candidate_slug = base
        for _ in range(5):
            if not await self.is_slug_taken(candidate_slug):
                return candidate_slug
            candidate_slug = f"{base[:90]}-{secrets.token_hex(2)}"
        raise ConflictError("Unable to allocate a unique portfolio slug.")

    async def lock_for_update(self, candidate_id: UUID) -> None:
        """Acquire a row-level `FOR UPDATE` lock on `candidate_id` to serialize mutations."""
        await self._session.execute(
            select(Candidate.id).where(Candidate.id == candidate_id).with_for_update()
        )

    async def bump_index_version(self, candidate_id: UUID) -> None:
        """Atomically increment `candidates.index_version` to invalidate stale caches."""
        await self._session.execute(
            update(Candidate)
            .where(Candidate.id == candidate_id)
            .values(index_version=Candidate.index_version + 1)
        )

    async def update_profile_json(
        self,
        candidate_id: UUID,
        profile_json: dict[str, Any],
    ) -> None:
        """Persist `profile_json` directly for `candidate_id`."""
        await self._session.execute(
            update(Candidate).where(Candidate.id == candidate_id).values(profile_json=profile_json)
        )
