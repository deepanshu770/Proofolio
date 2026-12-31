"""Pure ASGI observability middleware for request IDs and structured access logs."""

import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import (
    bind_request_context,
    clear_request_context,
    get_logger,
)

logger = get_logger(__name__)
_LOW_NOISE_ROUTES = frozenset({"/health", "/ping"})
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _resolve_route_template(scope: Scope) -> str:
    """Return the matched FastAPI route template for structured access logs."""
    route = scope.get("route")
    path_format = getattr(route, "path_format", None)
    if isinstance(path_format, str) and path_format:
        return path_format
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    return "unmatched"


def _extract_request_id(headers: list[tuple[bytes, bytes]]) -> str:
    """Return a sanitized incoming `X-Request-ID` header or generate a fresh UUID4."""
    for raw_name, raw_val in headers:
        if raw_name.lower() == b"x-request-id":
            candidate = raw_val.decode("latin-1").strip()
            if _SAFE_REQUEST_ID_RE.match(candidate):
                return candidate
    return str(uuid.uuid4())


def _upsert_header(
    headers: list[tuple[bytes, bytes]],
    name: bytes,
    value: bytes,
) -> list[tuple[bytes, bytes]]:
    """Replace or append a case-insensitive header entry in an ASGI header list."""
    lower_name = name.lower()
    filtered = [(k, v) for k, v in headers if k.lower() != lower_name]
    filtered.append((name, value))
    return filtered


class ObservabilityMiddleware:
    """Pure ASGI middleware for `X-Request-ID` propagation and JSON access logs."""

    def __init__(self, app: ASGIApp) -> None:
        """Store the wrapped ASGI application."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Wrap HTTP requests with request-ID binding, latency tracking, and access logging."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        clear_request_context()
        raw_headers: list[tuple[bytes, bytes]] = list(scope.get("headers") or [])
        request_id = _extract_request_id(raw_headers)
        method = str(scope.get("method", "GET")).upper()
        bind_request_context(request_id=request_id, method=method)

        start = time.perf_counter()
        status_code = 500
        route_template = "unmatched"

        async def send_wrapper(message: Message) -> None:
            """Capture status code and inject `X-Request-ID` on response start."""
            nonlocal status_code, route_template
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                route_template = _resolve_route_template(scope)
                bind_request_context(route=route_template)
                headers = list(message.get("headers") or [])
                message["headers"] = _upsert_header(
                    headers,
                    b"x-request-id",
                    request_id.encode("latin-1"),
                )
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            route_template = _resolve_route_template(scope)
            bind_request_context(route=route_template)
            logger.exception(
                "http_request_failed",
                route=route_template,
                status_code=500,
                error=str(exc),
            )
            raise
        finally:
            duration_seconds = max(0.0, time.perf_counter() - start)
            latency_ms = round(duration_seconds * 1000.0, 2)
            route_template = _resolve_route_template(scope)
            bind_request_context(route=route_template)

            log_fn = logger.debug if route_template in _LOW_NOISE_ROUTES else logger.info
            log_fn(
                "http_request_completed",
                route=route_template,
                status_code=status_code,
                latency_ms=latency_ms,
            )
            clear_request_context()
