"""Domain exception hierarchy with HTTP status codes and safe client messages."""

from typing import Any

import httpx

try:
    import httpx2

    TIMEOUT_EXCEPTIONS: tuple[type[Exception], ...] = (
        TimeoutError,
        httpx.TimeoutException,
        httpx2.TimeoutException,
    )
    HTTP_CLIENT_EXCEPTIONS: tuple[type[Exception], ...] = (
        httpx.HTTPError,
        httpx2.HTTPError,
    )
except ImportError:
    TIMEOUT_EXCEPTIONS = (TimeoutError, httpx.TimeoutException)
    HTTP_CLIENT_EXCEPTIONS = (httpx.HTTPError,)


class AppError(Exception):
    """Base application error separating client-safe messages from internal details."""

    default_status_code: int = 500
    default_error_code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
        internal_message: str | None = None,
        headers: dict[str, str] | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        """Initialize the domain exception with safe client text and optional internal context."""
        super().__init__(message)
        self.message = message
        self.status_code = status_code if status_code is not None else self.default_status_code
        self.error_code = error_code or self.default_error_code
        self.internal_message = internal_message
        self.headers = headers
        self.context = context or {}


class BadRequestError(AppError):
    """Raised when request parameters or payloads violate business rules."""

    default_status_code = 400
    default_error_code = "bad_request"


class AuthenticationError(AppError):
    """Raised when credentials or tokens are missing, invalid, or expired."""

    default_status_code = 401
    default_error_code = "authentication_failed"


class AuthorizationError(AppError):
    """Raised when an authenticated caller is forbidden from accessing a resource."""

    default_status_code = 403
    default_error_code = "forbidden"


class NotFoundError(AppError, LookupError):
    """Raised when a requested candidate-scoped resource does not exist."""

    default_status_code = 404
    default_error_code = "not_found"


class ConflictError(AppError):
    """Raised when an operation conflicts with existing state (e.g. duplicate slug)."""

    default_status_code = 409
    default_error_code = "conflict"


class RateLimitError(AppError):
    """Raised when a caller exceeds a rate limit threshold."""

    default_status_code = 429
    default_error_code = "rate_limit_exceeded"


class ExternalServiceError(AppError):
    """Raised when an upstream API (Gemini, GitHub) fails or returns invalid data."""

    default_status_code = 502
    default_error_code = "external_service_error"


class ServiceTimeoutError(AppError):
    """Raised when an upstream dependency times out."""

    default_status_code = 504
    default_error_code = "gateway_timeout"


class StorageError(AppError):
    """Raised when object storage (S3/MinIO) operations fail."""

    default_status_code = 502
    default_error_code = "storage_error"


class ConfigurationError(AppError):
    """Raised when required server configuration or secrets are invalid."""

    default_status_code = 500
    default_error_code = "configuration_error"
