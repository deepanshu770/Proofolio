"""Ingestion-specific exceptions and sanitized user-facing error formatting."""

from botocore.exceptions import BotoCoreError, ClientError
from google.genai.errors import APIError
from sqlalchemy.exc import SQLAlchemyError

from app.core.exceptions import (
    HTTP_CLIENT_EXCEPTIONS,
    TIMEOUT_EXCEPTIONS,
    AppError,
    ConflictError,
)

MAX_ERROR_MESSAGE_LENGTH = 1000

EXPECTED_INGESTION_ERRORS = (
    AppError,
    APIError,
    BotoCoreError,
    ClientError,
    SQLAlchemyError,
    *HTTP_CLIENT_EXCEPTIONS,
    TimeoutError,
    LookupError,
    ValueError,
    OSError,
)


class ResumeAlreadyParsingError(ConflictError, RuntimeError):
    """Raised when a candidate uploads a resume while another resume is queued or parsing."""

    default_status_code = 409
    default_error_code = "resume_already_parsing"


def format_ingestion_error_message(error: Exception) -> str:
    """Return a sanitized, concise error string safe for candidate UI display."""
    if isinstance(error, AppError):
        return error.message[:MAX_ERROR_MESSAGE_LENGTH]
    if isinstance(error, APIError):
        status_code = getattr(error, "code", None)
        code_suffix = f" ({status_code})" if status_code is not None else ""
        return f"AI provider error{code_suffix} during document processing. Please retry."
    if isinstance(error, TIMEOUT_EXCEPTIONS):
        return "Document processing timed out while contacting an upstream service. Please retry."
    if isinstance(error, (BotoCoreError, ClientError)):
        return "Document storage transfer failed. Please retry."
    if isinstance(error, SQLAlchemyError):
        return "Database error while saving indexed document. Please retry."
    if isinstance(error, (ValueError, LookupError)):
        return str(error)[:MAX_ERROR_MESSAGE_LENGTH]
    return "Unexpected processing error. Please retry or re-upload the document."
