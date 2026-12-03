import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import SecurityError, verify_access_jwt, verify_internal_secret

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedCandidate:
    """Verified candidate identity extracted from backend HS256 JWT."""

    candidate_id: uuid.UUID
    slug: str


async def require_internal_secret(
    x_internal_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
) -> None:
    """Guard internal server-to-server routes with X-Internal-Secret."""
    if not verify_internal_secret(x_internal_secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing internal API secret.",
        )


async def get_current_candidate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> AuthenticatedCandidate:
    """Authenticate candidate dashboard endpoints using Authorization: Bearer <jwt>."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )
    try:
        payload = verify_access_jwt(credentials.credentials)
        candidate_uuid = uuid.UUID(str(payload["sub"]))
    except (SecurityError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
        ) from exc

    return AuthenticatedCandidate(
        candidate_id=candidate_uuid,
        slug=str(payload.get("slug", "")),
    )
