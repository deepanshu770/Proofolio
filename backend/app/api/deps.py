"""Shared FastAPI dependencies for auth, infrastructure adapters, services, and rate limits."""

import ipaddress
import time
import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Annotated, Any

import redis.asyncio as aioredis
from fastapi import Depends, Header, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import AuthenticationError, RateLimitError
from app.core.logging import bind_request_context, get_logger
from app.core.redis_client import get_redis_client
from app.core.s3_client import S3StorageService
from app.core.security import SecurityError, verify_access_jwt, verify_internal_secret
from app.services.auth_service import AuthService
from app.services.candidate_service import CandidateService
from app.services.dev_auth import is_dev_auth_bypass_enabled, upsert_dev_mock_candidate
from app.services.document_service import DocumentService
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncService
from app.services.public_portfolio_service import PublicPortfolioService

logger = get_logger(__name__)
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


def get_s3_service() -> S3StorageService:
    """Dependency factory for `S3StorageService`."""
    return S3StorageService()


def get_gemini_service() -> GeminiService:
    """Dependency factory for `GeminiService`."""
    return GeminiService()


def get_github_service() -> GitHubSyncService:
    """Dependency factory for `GitHubSyncService`."""
    return GitHubSyncService()


def get_auth_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthService:
    """Dependency factory for `AuthService`."""
    return AuthService(db)


def get_candidate_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> CandidateService:
    """Dependency factory for `CandidateService`."""
    return CandidateService(db)


def get_document_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DocumentService:
    """Dependency factory for `DocumentService`."""
    return DocumentService(db)


def get_public_portfolio_service(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PublicPortfolioService:
    """Dependency factory for `PublicPortfolioService`."""
    return PublicPortfolioService(db)


async def require_internal_secret(
    x_internal_secret: Annotated[str | None, Header(alias="X-Internal-Secret")] = None,
) -> None:
    """Guard internal server-to-server routes with X-Internal-Secret."""
    if not verify_internal_secret(x_internal_secret):
        raise AuthenticationError("Invalid or missing internal API secret.")


async def get_current_candidate(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> AuthenticatedCandidate:
    """Authenticate candidate dashboard endpoints using Authorization: Bearer <jwt>."""
    if credentials is None:
        if request.headers.get("authorization") is not None:
            raise AuthenticationError("Invalid authorization header.")
        if is_dev_auth_bypass_enabled():
            candidate = await upsert_dev_mock_candidate(db)
            bind_request_context(candidate_id=str(candidate.id))
            return AuthenticatedCandidate(
                candidate_id=candidate.id,
                slug=candidate.slug,
            )
        raise AuthenticationError("Missing bearer token.")

    if not credentials.credentials:
        raise AuthenticationError("Missing bearer token.")
    try:
        payload = verify_access_jwt(credentials.credentials)
        candidate_uuid = uuid.UUID(str(payload["sub"]))
    except (SecurityError, ValueError) as exc:
        raise AuthenticationError("Invalid or expired access token.") from exc

    bind_request_context(candidate_id=str(candidate_uuid))
    return AuthenticatedCandidate(
        candidate_id=candidate_uuid,
        slug=str(payload.get("slug", "")),
    )


def get_redis_dependency() -> aioredis.Redis:
    """Dependency factory returning the shared async Redis client."""
    return get_redis_client()


def _parse_ip(raw: str) -> str | None:
    """Validate and normalize an IPv4/IPv6 address string, returning None if invalid."""
    try:
        return str(ipaddress.ip_address(raw.strip()))
    except ValueError:
        return None


_TRUSTED_PROXY_NETWORKS = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
)


def _is_trusted_proxy_peer(peer_ip: str | None) -> bool:
    """Return True when the direct socket peer is a loopback or RFC1918/ULA proxy IP."""
    if not peer_ip:
        return False
    try:
        addr = ipaddress.ip_address(peer_ip)
    except ValueError:
        return False
    return any(addr in net for net in _TRUSTED_PROXY_NETWORKS)


def _extract_client_ip(request: Request) -> str:
    """Resolve client IP safely, trusting rightmost `X-Forwarded-For` only from proxy peers."""
    peer_host = request.client.host if request.client else None
    peer_ip = _parse_ip(peer_host) if peer_host else None

    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and _is_trusted_proxy_peer(peer_ip):
        # Reverse proxies append the real client IP on the right; taking the rightmost
        # valid entry prevents clients from spoofing the leftmost entry.
        for raw_part in reversed(forwarded.split(",")):
            parsed = _parse_ip(raw_part)
            if parsed is not None:
                return parsed

    if peer_ip is not None:
        return peer_ip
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
                raise RateLimitError(
                    f"Rate limit exceeded for {action}. Max {limit} requests per {window_seconds // 60} minutes.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(window_seconds)},
                )

            write_pipe = redis.pipeline()
            write_pipe.zadd(key, {f"{now_ms}:{uuid.uuid4().hex[:8]}": now_ms})
            write_pipe.expire(key, window_seconds + 5)
            await write_pipe.execute()
        except RedisError as exc:
            # Fail open only if Redis is transiently unreachable, but record telemetry
            logger.warning("rate_limit_redis_unavailable", action=action, error=str(exc))
            return

    return _limiter
