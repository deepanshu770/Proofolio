"""Tests for development-environment authentication bypass endpoints and dependencies."""

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import verify_access_jwt
from app.main import app
from app.models.candidate import Candidate
from app.schemas.portfolio import CandidatePortfolioSchema
from app.services.dev_auth import DEV_MOCK_EMAIL, DEV_MOCK_GITHUB_ID, DEV_MOCK_SLUG


@pytest.fixture
def set_bypass_env():
    """Temporarily set DEV_AUTH_BYPASS and ENVIRONMENT and clear settings cache."""
    prev_bypass = os.environ.get("DEV_AUTH_BYPASS")
    prev_env = os.environ.get("ENVIRONMENT")

    def _apply(bypass: str, environment: str) -> None:
        os.environ["DEV_AUTH_BYPASS"] = bypass
        os.environ["ENVIRONMENT"] = environment
        get_settings.cache_clear()

    yield _apply

    for key, prev in (("DEV_AUTH_BYPASS", prev_bypass), ("ENVIRONMENT", prev_env)):
        if prev is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = prev
    get_settings.cache_clear()


@pytest.fixture
async def cleanup_dev_mock_candidate() -> AsyncIterator[None]:
    """Ensure test-created dev mock candidate rows are removed after each test."""
    yield
    async with AsyncSessionLocal() as session:
        await session.execute(delete(Candidate).where(Candidate.github_id == DEV_MOCK_GITHUB_ID))
        await session.commit()


async def test_dev_bypass_endpoint_rejects_when_disabled_or_production(set_bypass_env) -> None:
    """POST /api/internal/auth/dev-bypass must return 403 unless bypass=true and env is local/dev."""
    set_bypass_env("false", "local")
    secret = get_settings().INTERNAL_API_SECRET

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        unauth = await client.post("/api/internal/auth/dev-bypass")
        assert unauth.status_code == 401

        disabled_resp = await client.post(
            "/api/internal/auth/dev-bypass",
            headers={"X-Internal-Secret": secret},
        )
        assert disabled_resp.status_code == 403

        set_bypass_env("true", "production")
        prod_resp = await client.post(
            "/api/internal/auth/dev-bypass",
            headers={"X-Internal-Secret": secret},
        )
        assert prod_resp.status_code == 403


async def test_dev_bypass_endpoint_upserts_mock_candidate_and_returns_valid_jwt(
    set_bypass_env,
    cleanup_dev_mock_candidate,
) -> None:
    """POST /api/internal/auth/dev-bypass idempotently creates mock candidate and returns valid JWT."""
    set_bypass_env("true", "local")
    secret = get_settings().INTERNAL_API_SECRET

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        first = await client.post(
            "/api/internal/auth/dev-bypass",
            headers={"X-Internal-Secret": secret},
        )
        assert first.status_code == 200, first.text
        first_data = first.json()

        claims = verify_access_jwt(first_data["access_jwt"])
        assert claims["sub"] == first_data["candidate_id"]
        assert claims["slug"] == first_data["slug"] == DEV_MOCK_SLUG

        # Idempotent second call in "development" environment reuses same candidate row
        set_bypass_env("true", "development")
        second = await client.post(
            "/api/internal/auth/dev-bypass",
            headers={"X-Internal-Secret": secret},
        )
        assert second.status_code == 200, second.text
        second_data = second.json()
        assert second_data["candidate_id"] == first_data["candidate_id"]
        assert second_data["slug"] == first_data["slug"]

    async with AsyncSessionLocal() as session:
        row = (
            await session.execute(
                select(Candidate).where(Candidate.github_id == DEV_MOCK_GITHUB_ID)
            )
        ).scalar_one()
        assert row.email == DEV_MOCK_EMAIL
        assert row.is_published is True
        validated_profile = CandidatePortfolioSchema.model_validate(row.profile_json)
        assert validated_profile.full_name
        assert len(validated_profile.experience) >= 1
        assert len(validated_profile.projects) >= 1


async def test_get_current_candidate_bypass_vs_invalid_token(
    set_bypass_env,
    cleanup_dev_mock_candidate,
) -> None:
    """get_current_candidate must bypass only when no Authorization header is sent in local/dev."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        # Disabled by default in tests -> 401 without token
        set_bypass_env("false", "local")
        no_auth_disabled = await client.get("/api/candidate/me")
        assert no_auth_disabled.status_code == 401

        # Enabled in production -> still 401 without token
        set_bypass_env("true", "production")
        no_auth_prod = await client.get("/api/candidate/me")
        assert no_auth_prod.status_code == 401

        # Enabled in local -> 200 with mock candidate when Authorization header is omitted
        set_bypass_env("true", "local")
        bypass_resp = await client.get("/api/candidate/me")
        assert bypass_resp.status_code == 200, bypass_resp.text
        me_data = bypass_resp.json()
        assert me_data["slug"] == DEV_MOCK_SLUG
        assert me_data["email"] == DEV_MOCK_EMAIL
        assert me_data["is_published"] is True
        CandidatePortfolioSchema.model_validate(me_data["profile_json"])

        # Explicit invalid Bearer token MUST still return 401 even when bypass is active
        invalid_bearer = await client.get(
            "/api/candidate/me",
            headers={"Authorization": "Bearer invalid.jwt.token"},
        )
        assert invalid_bearer.status_code == 401

        # Malformed Authorization header MUST still return 401 even when bypass is active
        malformed_auth = await client.get(
            "/api/candidate/me",
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        assert malformed_auth.status_code == 401
