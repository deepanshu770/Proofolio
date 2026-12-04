import time
import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

import redis.asyncio as aioredis
from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError

from app.core.logging import bind_request_context
from app.core.metrics import record_rate_limit_hit
from app.core.redis_client import get_redis_client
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

    bind_request_context(candidate_id=str(candidate_uuid))
    return AuthenticatedCandidate(
        candidate_id=candidate_uuid,
        slug=str(payload.get("slug", "")),
    )


def get_redis_dependency() -> aioredis.Redis:
    """Dependency factory returning the shared async Redis client."""
    return get_redis_client()


def _extract_client_ip(request: Request) -> str:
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
                record_rate_limit_hit(action)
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
