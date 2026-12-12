"""Structured logging setup with request-context binding and secret redaction."""

import logging
import re
import sys
from typing import Any

import structlog

_SENSITIVE_KEY_EXACT = frozenset(
    {
        "authorization",
        "token",
        "api_key",
        "password",
        "secret",
        "encrypted_github_token",
        "cookie",
        "set-cookie",
        "set_cookie",
        "x-internal-secret",
        "x_internal_secret",
        "gemini_api_key",
        "github_token_encryption_key",
        "langfuse_secret_key",
    }
)
_SAFE_TOKEN_METRIC_KEYS = frozenset(
    {
        "token_count",
        "token_type",
        "input_tokens",
        "output_tokens",
        "prompt_token_count",
        "candidates_token_count",
        "total_tokens",
    }
)
_SENSITIVE_KEY_SUFFIXES = ("_token", "_secret", "_api_key", "_password")

_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_GITHUB_TOKEN_RE = re.compile(r"\bgh[pousr]_[A-Za-z0-9_]+\b")
_GOOGLE_API_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z\-_]{35,}\b")


class _DynamicStdoutStream:
    """Stream proxy forwarding writes to current `sys.stdout` (supports pytest capsys)."""

    def write(self, data: str) -> int:
        """Write string output to the active `sys.stdout` stream."""
        return sys.stdout.write(data)

    def flush(self) -> None:
        """Flush the active `sys.stdout` stream."""
        sys.stdout.flush()


def _is_sensitive_key(key: str) -> bool:
    """Return True if a structured log field key holds a credential or secret."""
    normalized = key.strip().lower()
    if normalized in _SAFE_TOKEN_METRIC_KEYS:
        return False
    if normalized in _SENSITIVE_KEY_EXACT:
        return True
    return normalized.endswith(_SENSITIVE_KEY_SUFFIXES)


def scrub_secrets(value: str) -> str:
    """Redact Bearer tokens, GitHub tokens, and Google API keys embedded in strings."""
    value = _BEARER_RE.sub("Bearer [REDACTED]", value)
    value = _GITHUB_TOKEN_RE.sub("[REDACTED]", value)
    value = _GOOGLE_API_KEY_RE.sub("[REDACTED]", value)
    return value


# Retained as an alias for any internal callers expecting the legacy name.
_scrub_string = scrub_secrets


def _redact_value(value: Any, key: str | None = None) -> Any:
    """Recursively redact sensitive keys and secret patterns in log event values."""
    if key is not None and _is_sensitive_key(key):
        return "[REDACTED]"
    if isinstance(value, dict):
        return {k: _redact_value(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    if isinstance(value, str):
        return scrub_secrets(value)
    return value


def redact_sensitive_fields(
    _logger: Any,
    _method_name: str,
    event_dict: dict[str, Any],
) -> dict[str, Any]:
    """Structlog processor redacting secrets, tokens, API keys, and auth headers."""
    return {k: _redact_value(v, str(k)) for k, v in event_dict.items()}


def bind_request_context(**kwargs: Any) -> None:
    """Bind request-scoped structured fields into structlog contextvars."""
    clean = {k: v for k, v in kwargs.items() if v is not None}
    if clean:
        structlog.contextvars.bind_contextvars(**clean)


def clear_request_context() -> None:
    """Clear request-scoped structlog contextvars."""
    structlog.contextvars.clear_contextvars()


def get_request_context() -> dict[str, Any]:
    """Return a shallow copy of current bound structlog contextvars."""
    return dict(structlog.contextvars.get_contextvars())


def setup_logging(level: str = "INFO", log_format: str = "json") -> None:
    """Configure structlog and stdlib logging with JSON output and secret redaction."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)

    shared_processors: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        redact_sensitive_fields,
    ]

    renderer: Any = (
        structlog.dev.ConsoleRenderer()
        if log_format == "console"
        else structlog.processors.JSONRenderer()
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=shared_processors,
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(_DynamicStdoutStream())
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(numeric_level)

    for noisy_logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "sqlalchemy.engine", "httpx"):
        lg = logging.getLogger(noisy_logger_name)
        lg.handlers.clear()
        lg.propagate = True
        if noisy_logger_name in ("uvicorn.access", "sqlalchemy.engine", "httpx"):
            lg.setLevel(logging.WARNING)
        else:
            lg.setLevel(numeric_level)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """Return a structured logger bound to module name."""
    return structlog.get_logger(name)
