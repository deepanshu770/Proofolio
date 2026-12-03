import uuid

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, engine
from app.core.redis_client import close_redis_client
from app.core.s3_client import S3StorageService
from app.core.security import (
    SecurityError,
    create_access_jwt,
    decrypt_token,
    encrypt_token,
    verify_access_jwt,
)
from app.main import app
from app.models.candidate import Candidate


@pytest.fixture(scope="session", autouse=True)
async def cleanup_pools():
    """Dispose database and Redis pools cleanly at the end of the test session."""
    yield
    await close_redis_client()
    await engine.dispose()


async def test_health_endpoint() -> None:
    """GET /health must verify Postgres pgvector, Redis, and S3 MinIO bucket access."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload == {
        "status": "ok",
        "postgres_pgvector": True,
        "redis": True,
        "s3_bucket": True,
    }


def test_fernet_round_trip_and_tamper_rejection() -> None:
    """Fernet encryption must round-trip GitHub tokens and reject tampered ciphertexts."""
    raw_token = "gho_example_secret_token_1234567890"
    encrypted = encrypt_token(raw_token)
    assert encrypted != raw_token
    assert decrypt_token(encrypted) == raw_token

    with pytest.raises(SecurityError):
        decrypt_token(encrypted[:-4] + "AAAA")


def test_jwt_mint_and_verify() -> None:
    """HS256 JWTs must round-trip candidate_id + slug and reject invalid/expired tokens."""
    candidate_id = str(uuid.uuid4())
    slug = "ada-lovelace"
    token = create_access_jwt(candidate_id=candidate_id, slug=slug)
    claims = verify_access_jwt(token)

    assert claims["sub"] == candidate_id
    assert claims["slug"] == slug

    with pytest.raises(SecurityError):
        verify_access_jwt(token + "tampered")

    expired = create_access_jwt(candidate_id=candidate_id, slug=slug, expires_in_seconds=-10)
    with pytest.raises(SecurityError):
        verify_access_jwt(expired)


async def test_internal_github_sync_upsert_and_auth_guard() -> None:
    """POST /api/internal/auth/github-sync must enforce secret, encrypt token, and upsert."""
    settings = get_settings()
    test_github_id = f"gh-test-{uuid.uuid4().hex[:12]}"
    test_username = f"TestUser-{uuid.uuid4().hex[:6]}"
    first_token = "gho_first_token_value"
    rotated_token = "gho_rotated_token_value"

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        unauthorized = await client.post(
            "/api/internal/auth/github-sync",
            json={
                "github_id": test_github_id,
                "github_username": test_username,
                "email": "first@example.com",
                "github_access_token": first_token,
            },
        )
        assert unauthorized.status_code == 401

        wrong_secret = await client.post(
            "/api/internal/auth/github-sync",
            headers={"X-Internal-Secret": "wrong-secret"},
            json={
                "github_id": test_github_id,
                "github_username": test_username,
                "email": "first@example.com",
                "github_access_token": first_token,
            },
        )
        assert wrong_secret.status_code == 401

        created = await client.post(
            "/api/internal/auth/github-sync",
            headers={"X-Internal-Secret": settings.INTERNAL_API_SECRET},
            json={
                "github_id": test_github_id,
                "github_username": test_username,
                "email": "first@example.com",
                "github_access_token": first_token,
            },
        )
        assert created.status_code == 200, created.text
        created_data = created.json()

        claims = verify_access_jwt(created_data["access_jwt"])
        assert claims["sub"] == created_data["candidate_id"]
        assert claims["slug"] == created_data["slug"]
        assert created_data["slug"] == test_username.lower()

        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(Candidate).where(Candidate.github_id == test_github_id)
                )
            ).scalar_one()
            assert row.encrypted_github_token is not None
            assert row.encrypted_github_token != first_token
            assert decrypt_token(row.encrypted_github_token) == first_token

        updated = await client.post(
            "/api/internal/auth/github-sync",
            headers={"X-Internal-Secret": settings.INTERNAL_API_SECRET},
            json={
                "github_id": test_github_id,
                "github_username": test_username,
                "email": "updated@example.com",
                "github_access_token": rotated_token,
            },
        )
        assert updated.status_code == 200, updated.text
        updated_data = updated.json()
        assert updated_data["candidate_id"] == created_data["candidate_id"]
        assert updated_data["slug"] == created_data["slug"]

        async with AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(Candidate).where(Candidate.github_id == test_github_id)
                )
            ).scalar_one()
            assert row.email == "updated@example.com"
            assert decrypt_token(row.encrypted_github_token or "") == rotated_token

            await session.execute(delete(Candidate).where(Candidate.github_id == test_github_id))
            await session.commit()


async def test_s3_upload_and_presigned_download_minio() -> None:
    """S3StorageService must upload bytes to MinIO and serve via presigned GET URL."""
    s3 = S3StorageService()
    object_key = f"tests/milestone1-{uuid.uuid4().hex}.txt"
    payload = b"ProofFolio Milestone 1 S3 round-trip check"

    try:
        stored_key = await s3.upload_bytes(
            key=object_key,
            data=payload,
            content_type="text/plain",
        )
        assert stored_key == object_key

        direct_bytes = await s3.download_bytes(object_key)
        assert direct_bytes == payload

        presigned_url = s3.generate_presigned_download_url(object_key, expires_in=900)
        assert "X-Amz-Signature" in presigned_url

        async with httpx.AsyncClient() as http:
            resp = await http.get(presigned_url)
        assert resp.status_code == 200
        assert resp.content == payload
    finally:
        await s3.delete_object(object_key)
