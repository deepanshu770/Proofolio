"""Unit tests for S3 storage client addressing-style resolution."""

from app.core.config import get_settings
from app.core.s3_client import _build_s3_client, _resolve_s3_addressing_config


def test_resolve_addressing_style_auto_detects_tigris_and_minio() -> None:
    """Auto mode should use virtual-hosted style for Tigris and path style for MinIO."""
    assert _resolve_s3_addressing_config("https://t3.storage.dev", "auto") == {
        "addressing_style": "virtual"
    }
    assert _resolve_s3_addressing_config("https://fly.storage.tigris.dev", "auto") == {
        "addressing_style": "virtual"
    }
    assert _resolve_s3_addressing_config("http://localhost:9000", "auto") == {
        "addressing_style": "path"
    }
    assert _resolve_s3_addressing_config("", "auto") == {}


def test_resolve_addressing_style_respects_explicit_override() -> None:
    """Explicit S3_ADDRESSING_STYLE should override endpoint-based detection."""
    assert _resolve_s3_addressing_config("http://localhost:9000", "virtual") == {
        "addressing_style": "virtual"
    }
    assert _resolve_s3_addressing_config("https://t3.storage.dev", "path") == {
        "addressing_style": "path"
    }


def test_build_s3_client_presigns_tigris_with_virtual_host(monkeypatch) -> None:
    """Presigned URLs for Tigris endpoints must place the bucket in the host."""
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://t3.storage.dev")
    monkeypatch.setenv("S3_PUBLIC_ENDPOINT_URL", "https://t3.storage.dev")
    monkeypatch.setenv("S3_ADDRESSING_STYLE", "auto")
    monkeypatch.setenv("AWS_REGION", "auto")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "tid_test_key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "tsec_test_secret")

    get_settings.cache_clear()
    _build_s3_client.cache_clear()
    try:
        client = _build_s3_client("")
        url = client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": "my-tigris-bucket", "Key": "resumes/sample.pdf"},
            ExpiresIn=300,
        )
        assert url.startswith("https://my-tigris-bucket.t3.storage.dev/resumes/sample.pdf")
    finally:
        get_settings.cache_clear()
        _build_s3_client.cache_clear()
