import os

import pytest

from app.core.config import get_settings
from app.core.s3_client import _build_s3_client
from app.core.tracing import get_tracer


@pytest.fixture(scope="session", autouse=True)
def configure_test_environment() -> None:
    """Disable external telemetry, force dev bypass off, and align local MinIO credentials."""
    prev_langfuse = os.environ.get("LANGFUSE_ENABLED")
    prev_otel = os.environ.get("OTEL_ENABLED")
    prev_aws_key = os.environ.get("AWS_ACCESS_KEY_ID")
    prev_aws_secret = os.environ.get("AWS_SECRET_ACCESS_KEY")
    prev_dev_auth_bypass = os.environ.get("DEV_AUTH_BYPASS")

    os.environ["LANGFUSE_ENABLED"] = "false"
    os.environ["OTEL_ENABLED"] = "false"
    os.environ["DEV_AUTH_BYPASS"] = "false"
    get_settings.cache_clear()
    settings = get_settings()
    endpoint = (settings.S3_ENDPOINT_URL or "").strip()
    if endpoint.startswith(("http://localhost", "http://127.0.0.1", "http://minio")):
        os.environ["AWS_ACCESS_KEY_ID"] = os.environ.get("MINIO_ROOT_USER") or "minioadmin"
        os.environ["AWS_SECRET_ACCESS_KEY"] = os.environ.get("MINIO_ROOT_PASSWORD") or "minioadmin"

    get_settings.cache_clear()
    _build_s3_client.cache_clear()
    get_tracer.cache_clear()
    yield
    for key, prev in (
        ("LANGFUSE_ENABLED", prev_langfuse),
        ("OTEL_ENABLED", prev_otel),
        ("AWS_ACCESS_KEY_ID", prev_aws_key),
        ("AWS_SECRET_ACCESS_KEY", prev_aws_secret),
        ("DEV_AUTH_BYPASS", prev_dev_auth_bypass),
    ):
        if prev is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = prev
    get_tracer.cache_clear()
    _build_s3_client.cache_clear()
    get_settings.cache_clear()
