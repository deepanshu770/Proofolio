"""Internal server-to-server endpoints invoked by Auth.js on OAuth sign-in."""

import re
import secrets
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_internal_secret
from app.core.database import get_db
from app.core.exceptions import AuthorizationError, ConflictError
from app.core.security import create_access_jwt, encrypt_token
from app.models.candidate import Candidate
from app.schemas.auth import GitHubSyncRequest, GitHubSyncResponse
from app.services.dev_auth import is_dev_auth_bypass_enabled, upsert_dev_mock_candidate

router = APIRouter(prefix="/api/internal", tags=["internal"])

_SLUG_CLEAN_RE = re.compile(r"[^a-z0-9-]+")


def _normalize_slug(username: str) -> str:
    """Derive a clean lowercase URL slug from a GitHub username."""
    cleaned = _SLUG_CLEAN_RE.sub("-", username.strip().lower()).strip("-")
    return cleaned[:90] or f"user-{secrets.token_hex(3)}"


async def _allocate_unique_slug(db: AsyncSession, username: str) -> str:
    """Generate a unique slug for a newly created candidate."""
    base = _normalize_slug(username)
    candidate_slug = base
    for attempt in range(5):
        existing = await db.execute(select(Candidate.id).where(Candidate.slug == candidate_slug))
        if existing.scalar_one_or_none() is None:
            return candidate_slug
        suffix = secrets.token_hex(2)
        candidate_slug = f"{base[:90]}-{suffix}"
    raise ConflictError("Unable to allocate a unique portfolio slug.")


@router.post(
    "/auth/github-sync",
    response_model=GitHubSyncResponse,
    dependencies=[Depends(require_internal_secret)],
)
async def github_sync(
    payload: GitHubSyncRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GitHubSyncResponse:
    """Upsert a candidate from Auth.js GitHub OAuth, encrypt their token, and mint a JWT."""
    encrypted_token = encrypt_token(payload.github_access_token)

    result = await db.execute(
        select(Candidate).where(Candidate.github_id == payload.github_id)
    )
    candidate = result.scalar_one_or_none()

    if candidate is None:
        slug = await _allocate_unique_slug(db, payload.github_username)
        candidate = Candidate(
            github_id=payload.github_id,
            github_username=payload.github_username,
            email=payload.email,
            slug=slug,
            encrypted_github_token=encrypted_token,
        )
        db.add(candidate)
    else:
        candidate.github_username = payload.github_username
        if payload.email is not None:
            candidate.email = payload.email
        candidate.encrypted_github_token = encrypted_token

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError("Candidate account conflict while syncing GitHub profile.") from exc
    await db.refresh(candidate)

    access_jwt = create_access_jwt(candidate_id=str(candidate.id), slug=candidate.slug)
    return GitHubSyncResponse(
        candidate_id=str(candidate.id),
        slug=candidate.slug,
        access_jwt=access_jwt,
    )


@router.post(
    "/auth/dev-bypass",
    response_model=GitHubSyncResponse,
    dependencies=[Depends(require_internal_secret)],
)
async def dev_auth_bypass(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> GitHubSyncResponse:
    """Issue a mock candidate session JWT when local development auth bypass is enabled."""
    if not is_dev_auth_bypass_enabled():
        raise AuthorizationError("Development auth bypass is disabled in this environment.")

    candidate = await upsert_dev_mock_candidate(db)
    access_jwt = create_access_jwt(candidate_id=str(candidate.id), slug=candidate.slug)
    return GitHubSyncResponse(
        candidate_id=str(candidate.id),
        slug=candidate.slug,
        access_jwt=access_jwt,
    )
