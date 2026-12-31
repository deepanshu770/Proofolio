"""Centralized FastAPI exception handlers returning sanitized structured errors."""

import re
from typing import Any

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from google.genai.errors import APIError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.core.exceptions import TIMEOUT_EXCEPTIONS, AppError
from app.core.logging import get_logger, get_request_context
from app.schemas.error import ErrorDetail, ErrorResponse, ValidationErrorItem

logger = get_logger(__name__)
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

_STATUS_TO_CODE: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "bad_request",
    status.HTTP_401_UNAUTHORIZED: "unauthorized",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "validation_error",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limit_exceeded",
    status.HTTP_502_BAD_GATEWAY: "bad_gateway",
    status.HTTP_503_SERVICE_UNAVAILABLE: "service_unavailable",
    status.HTTP_504_GATEWAY_TIMEOUT: "gateway_timeout",
}


def _current_request_id(request: Request) -> str | None:
    """Resolve and sanitize the active request ID from context or headers."""
    ctx_id = get_request_context().get("request_id")
    if isinstance(ctx_id, str) and _SAFE_REQUEST_ID_RE.match(ctx_id):
        return ctx_id
    header_id = request.headers.get("x-request-id")
    if header_id:
        candidate = header_id.strip()
        if _SAFE_REQUEST_ID_RE.match(candidate):
            return candidate
    return None


def _build_error_response(
    *,
    request: Request,
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
    errors: list[ValidationErrorItem] | None = None,
) -> JSONResponse:
    """Build a JSONResponse conforming to `ErrorResponse` with request correlation."""
    request_id = _current_request_id(request)
    payload = ErrorResponse(
        detail=message,
        error=ErrorDetail(
            code=code,
            message=message,
            request_id=request_id,
            errors=errors,
        ),
    )
    response_headers = dict(headers) if headers else {}
    if request_id and "X-Request-ID" not in response_headers:
        response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(exclude_none=True),
        headers=response_headers or None,
    )


def _format_validation_field(loc: tuple[Any, ...]) -> str:
    """Format a Pydantic `loc` tuple into a dot-separated field path."""
    parts = [str(part) for part in loc if part not in ("body", "query", "path", "header")]
    return ".".join(parts) if parts else "request"


async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    """Log and serialize domain `AppError` instances."""
    log_payload: dict[str, Any] = {
        "error_code": exc.error_code,
        "status_code": exc.status_code,
        "path": request.url.path,
        "client_message": exc.message,
    }
    if exc.internal_message:
        log_payload["internal_message"] = exc.internal_message
    if exc.context:
        log_payload["context"] = exc.context

    if exc.status_code >= 500:
        logger.error("domain_error", **log_payload)
    else:
        logger.warning("domain_client_error", **log_payload)

    return _build_error_response(
        request=request,
        status_code=exc.status_code,
        code=exc.error_code,
        message=exc.message,
        headers=exc.headers,
    )


async def _handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
    """Normalize FastAPI/Starlette `HTTPException` payloads into `ErrorResponse`."""
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    code = _STATUS_TO_CODE.get(exc.status_code, "http_error")
    headers = dict(exc.headers) if exc.headers else None
    return _build_error_response(
        request=request,
        status_code=exc.status_code,
        code=code,
        message=message,
        headers=headers,
    )


async def _handle_validation_error(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Convert Pydantic/FastAPI request validation errors into clean field items."""
    items: list[ValidationErrorItem] = []
    for err in exc.errors():
        loc = tuple(err.get("loc") or ())
        items.append(
            ValidationErrorItem(
                field=_format_validation_field(loc),
                message=str(err.get("msg") or "Invalid value."),
                type=str(err.get("type") or "value_error"),
            )
        )

    summary = (
        "; ".join(f"{item.field}: {item.message}" for item in items[:3])
        if items
        else "Request validation failed."
    )
    logger.warning(
        "request_validation_failed",
        path=request.url.path,
        error_count=len(items),
    )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="validation_error",
        message=summary,
        errors=items,
    )


async def _handle_gemini_api_error(request: Request, exc: APIError) -> JSONResponse:
    """Translate unhandled `google-genai` APIError into a safe gateway/rate-limit response."""
    code_num = getattr(exc, "code", None)
    logger.error(
        "upstream_gemini_error",
        path=request.url.path,
        upstream_code=code_num,
        error=str(exc),
    )
    if code_num == 429:
        return _build_error_response(
            request=request,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="ai_rate_limited",
            message="Gemini model is not responding due to free-tier rate limits. Please try again shortly.",
        )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_502_BAD_GATEWAY,
        code="ai_service_unavailable",
        message="Gemini model is not responding due to free-tier availability limits. Please try again shortly.",
    )


async def _handle_timeout_error(request: Request, exc: Exception) -> JSONResponse:
    """Translate upstream timeout errors into HTTP 504 without leaking internals."""
    logger.error(
        "upstream_timeout",
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc),
    )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        code="gateway_timeout",
        message="Upstream service timed out. Please try again.",
    )


async def _handle_storage_error(request: Request, exc: Exception) -> JSONResponse:
    """Translate S3/MinIO errors into HTTP 502 without leaking bucket/endpoint details."""
    logger.error(
        "storage_operation_failed",
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc),
    )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_502_BAD_GATEWAY,
        code="storage_error",
        message="Document storage is temporarily unavailable. Please try again.",
    )


async def _handle_database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    """Translate SQLAlchemy errors into 409 (integrity) or 503 without leaking SQL."""
    if isinstance(exc, IntegrityError):
        logger.warning(
            "database_integrity_conflict",
            path=request.url.path,
            error_type=type(exc).__name__,
        )
        return _build_error_response(
            request=request,
            status_code=status.HTTP_409_CONFLICT,
            code="conflict",
            message="Resource conflicts with an existing record.",
        )

    logger.error(
        "database_operation_failed",
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc),
    )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        code="database_unavailable",
        message="Database service is temporarily unavailable. Please try again.",
    )


async def _handle_unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler ensuring unhandled exceptions never leak raw tracebacks."""
    logger.exception(
        "unhandled_server_error",
        path=request.url.path,
        error_type=type(exc).__name__,
        error=str(exc),
    )
    return _build_error_response(
        request=request,
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="internal_error",
        message="An unexpected internal error occurred.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all global FastAPI exception handlers on `app`."""
    app.add_exception_handler(AppError, _handle_app_error)  # type: ignore[arg-type]
    app.add_exception_handler(HTTPException, _handle_http_exception)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _handle_validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(APIError, _handle_gemini_api_error)  # type: ignore[arg-type]
    for timeout_exc in TIMEOUT_EXCEPTIONS:
        app.add_exception_handler(timeout_exc, _handle_timeout_error)
    app.add_exception_handler(BotoCoreError, _handle_storage_error)
    app.add_exception_handler(ClientError, _handle_storage_error)
    app.add_exception_handler(SQLAlchemyError, _handle_database_error)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _handle_unhandled_error)
