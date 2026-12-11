"""Standardized API error response schemas."""

from pydantic import BaseModel


class ValidationErrorItem(BaseModel):
    """Single field validation failure entry."""

    field: str
    message: str
    type: str


class ErrorDetail(BaseModel):
    """Machine-readable error metadata included in all API error responses."""

    code: str
    message: str
    request_id: str | None = None
    errors: list[ValidationErrorItem] | None = None


class ErrorResponse(BaseModel):
    """Unified error envelope preserving top-level `detail` for FastAPI compatibility."""

    detail: str
    error: ErrorDetail
