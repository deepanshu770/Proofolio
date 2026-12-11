"""Shared FastAPI authentication, Redis, SSE headers, and rate-limiter dependencies."""

import time
import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

import redis.asyncio as aioredis
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.logging import bind_request_context
from app.core.redis_client import get_redis_client
from app.core.security import SecurityError, verify_access_jwt, verify_internal_secret
from app.services.dev_auth import is_dev_auth_bypass_enabled, upsert_dev_mock_candidate

bearer_scheme = HTTPBearer(auto_error=False)

SSE_RESPONSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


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
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> AuthenticatedCandidate:
    """Authenticate candidate dashboard endpoints using Authorization: Bearer <jwt>."""
    if credentials is None:
        if request.headers.get("authorization") is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authorization header.",
            )
        if is_dev_auth_bypass_enabled():
            candidate = await upsert_dev_mock_candidate(db)
            bind_request_context(candidate_id=str(candidate.id))
            return AuthenticatedCandidate(
                candidate_id=candidate.id,
                slug=candidate.slug,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
        )

    if not credentials.credentials:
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

    bind_request_context(candidate_id=str(candidate_uuid))
    return AuthenticatedCandidate(
        candidate_id=candidate_uuid,
        slug=str(payload.get("slug", "")),
    )


def get_redis_dependency() -> aioredis.Redis:
    """Dependency factory returning the shared async Redis client."""
    return get_redis_client()


def _extract_client_ip(request: Request) -> str:
    """Resolve the originating client IP from `X-Forwarded-For` or socket metadata."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def rate_limit(
    action: str,
    limit: int,
    window_seconds: int = 600,
) -> Callable[..., Coroutine[Any, Any, None]]:
    """Build a Redis sliding-window IP rate limiter dependency."""

    async def _limiter(
        request: Request,
        redis: Annotated[aioredis.Redis, Depends(get_redis_dependency)],
    ) -> None:
        """Enforce the sliding-window request limit for the current client IP."""
        client_ip = _extract_client_ip(request)
        key = f"ratelimit:{action}:{client_ip}"
        now_ms = int(time.time() * 1000)
        window_start = now_ms - (window_seconds * 1000)

        try:
            pipe = redis.pipeline()
            pipe.zremrangebyscore(key, "-inf", window_start)
            pipe.zcard(key)
            _, current_count = await pipe.execute()

            if int(current_count) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Rate limit exceeded for {action}. Max {limit} requests per {window_seconds // 60} minutes.",
                    headers={"Retry-After": str(window_seconds)},
                )

            write_pipe = redis.pipeline()
            write_pipe.zadd(key, {f"{now_ms}:{uuid.uuid4().hex[:8]}": now_ms})
            write_pipe.expire(key, window_seconds + 5)
            await write_pipe.execute()
        except RedisError:
            # Fail open only if Redis is transiently unreachable
            return

    return _limiter
