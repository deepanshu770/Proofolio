"""Application service for internal Auth.js GitHub OAuth sync and dev auth bypass."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthorizationError, ConflictError
from app.core.security import create_access_jwt, encrypt_token
from app.models.candidate import Candidate
from app.repositories.candidate_repo import CandidateRepository
from app.schemas.auth import GitHubSyncRequest, GitHubSyncResponse
from app.services.dev_auth import is_dev_auth_bypass_enabled, upsert_dev_mock_candidate


class AuthService:
    """Handles candidate OAuth upsert, token encryption, slug allocation, and JWT minting."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active database session and `CandidateRepository`."""
        self._session = session
        self._candidates = CandidateRepository(session)

    async def sync_github_user(self, payload: GitHubSyncRequest) -> GitHubSyncResponse:
        """Upsert a candidate from Auth.js GitHub OAuth and mint a backend HS256 JWT."""
        encrypted_token = encrypt_token(payload.github_access_token)
        candidate = await self._candidates.get_by_github_id(payload.github_id)

        if candidate is None:
            slug = await self._candidates.allocate_unique_slug(payload.github_username)
            candidate = Candidate(
                github_id=payload.github_id,
                github_username=payload.github_username,
                email=payload.email,
                slug=slug,
                encrypted_github_token=encrypted_token,
            )
            self._session.add(candidate)
        else:
            candidate.github_username = payload.github_username
            if payload.email is not None:
                candidate.email = payload.email
            candidate.encrypted_github_token = encrypted_token

        try:
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            raise ConflictError("Candidate account conflict while syncing GitHub profile.") from exc
        await self._session.refresh(candidate)

        access_jwt = create_access_jwt(candidate_id=str(candidate.id), slug=candidate.slug)
        return GitHubSyncResponse(
            candidate_id=str(candidate.id),
            slug=candidate.slug,
            access_jwt=access_jwt,
        )

    async def issue_dev_bypass_session(self) -> GitHubSyncResponse:
        """Issue a mock candidate session JWT when local development auth bypass is enabled."""
        if not is_dev_auth_bypass_enabled():
            raise AuthorizationError("Development auth bypass is disabled in this environment.")

        candidate = await upsert_dev_mock_candidate(self._session)
        access_jwt = create_access_jwt(candidate_id=str(candidate.id), slug=candidate.slug)
        return GitHubSyncResponse(
            candidate_id=str(candidate.id),
            slug=candidate.slug,
            access_jwt=access_jwt,
        )
