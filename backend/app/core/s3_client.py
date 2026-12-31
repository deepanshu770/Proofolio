"""Portable S3 storage client supporting local MinIO, Tigris, and AWS S3 IAM roles."""

import asyncio
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from app.core.config import get_settings


def _resolve_s3_addressing_config(endpoint_url: str, configured_style: str) -> dict[str, str]:
    """Return boto3 s3 config dict selecting virtual-hosted style for Tigris and path style for MinIO."""
    if configured_style in ("path", "virtual"):
        return {"addressing_style": configured_style}
    if not endpoint_url:
        return {}
    hostname = (urlparse(endpoint_url).hostname or "").lower()
    if hostname in ("t3.storage.dev", "tigris.dev") or hostname.endswith(
        (".t3.storage.dev", ".tigris.dev")
    ):
        return {"addressing_style": "virtual"}
    return {"addressing_style": "path"}


@lru_cache(maxsize=2)
def _build_s3_client(endpoint_override: str = "") -> BaseClient:
    """Build a cached boto3 S3 client for MinIO (path-style), Tigris (virtual), or native AWS S3."""
    settings = get_settings()
    endpoint_url = (endpoint_override or settings.S3_ENDPOINT_URL or "").strip()

    client_kwargs: dict[str, Any] = {
        "region_name": settings.AWS_REGION,
        "config": Config(
            signature_version="s3v4",
            s3=_resolve_s3_addressing_config(endpoint_url, settings.S3_ADDRESSING_STYLE),
        ),
    }

    if endpoint_url:
        client_kwargs["endpoint_url"] = endpoint_url

    if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY:
        client_kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
        client_kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY

    return boto3.client("s3", **client_kwargs)


def get_s3_client() -> BaseClient:
    """Return the cached internal S3 client used for server-side transfers."""
    return _build_s3_client("")


def get_public_presign_s3_client() -> BaseClient:
    """Return an S3 client targeting S3_PUBLIC_ENDPOINT_URL for browser presigned URLs."""
    settings = get_settings()
    public_endpoint = (settings.S3_PUBLIC_ENDPOINT_URL or "").strip()
    return _build_s3_client(public_endpoint)


class S3StorageService:
    """Async wrapper over boto3 S3 operations for portable MinIO/AWS S3 storage."""

    def __init__(self, client: BaseClient | None = None, bucket_name: str | None = None) -> None:
        """Initialize the storage service with optional injected boto3 client and bucket."""
        settings = get_settings()
        self._client = client or get_s3_client()
        self._presign_client = client or get_public_presign_s3_client()
        self._bucket = bucket_name or settings.S3_BUCKET_NAME

    async def check_bucket_access(self) -> bool:
        """Verify that the configured S3 bucket exists and is reachable."""
        await asyncio.to_thread(self._client.head_bucket, Bucket=self._bucket)
        return True

    async def upload_bytes(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/pdf",
    ) -> str:
        """Upload raw bytes to S3 under `key` and return the stored key."""
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    async def download_bytes(self, key: str) -> bytes:
        """Download and return the full byte payload of an S3 object."""
        response = await asyncio.to_thread(
            self._client.get_object,
            Bucket=self._bucket,
            Key=key,
        )
        body = response["Body"]
        try:
            return await asyncio.to_thread(body.read)
        finally:
            await asyncio.to_thread(body.close)

    async def delete_object(self, key: str) -> None:
        """Delete the specified object key from S3."""
        await asyncio.to_thread(
            self._client.delete_object,
            Bucket=self._bucket,
            Key=key,
        )

    def generate_presigned_download_url(self, key: str, expires_in: int = 900) -> str:
        """Generate a presigned GET URL with a 15-minute default expiry."""
        return self._presign_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires_in,
        )
