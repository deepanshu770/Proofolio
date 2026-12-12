"""Internal server-to-server endpoints invoked by Auth.js on OAuth sign-in."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_auth_service, require_internal_secret
from app.schemas.auth import GitHubSyncRequest, GitHubSyncResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/api/internal", tags=["internal"])


@router.post(
    "/auth/github-sync",
    response_model=GitHubSyncResponse,
    dependencies=[Depends(require_internal_secret)],
)
async def github_sync(
    payload: GitHubSyncRequest,
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> GitHubSyncResponse:
    """Upsert a candidate from Auth.js GitHub OAuth, encrypt their token, and mint a JWT."""
    return await auth_service.sync_github_user(payload)


@router.post(
    "/auth/dev-bypass",
    response_model=GitHubSyncResponse,
    dependencies=[Depends(require_internal_secret)],
)
async def dev_auth_bypass(
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> GitHubSyncResponse:
    """Issue a mock candidate session JWT when local development auth bypass is enabled."""
    return await auth_service.issue_dev_bypass_session()
