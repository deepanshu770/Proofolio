"""Unit tests for newly extracted architectural layers, ports, caches, and services."""

import ast
import uuid
from pathlib import Path
from typing import Any, Self

import pytest
from botocore.exceptions import ClientError
from pydantic import BaseModel
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError

from app.core.s3_client import S3StorageService
from app.domain.ports import (
    CachePort,
    ChatStreamerPort,
    EmbeddingPort,
    GitHubProviderPort,
    JDSynthesizerPort,
    ObjectStoragePort,
    PdfOcrPort,
    ResumeExtractorPort,
    RetrieverPort,
)
from app.models.candidate import Candidate
from app.repositories.retrieval_repo import RetrievalRepository
from app.schemas.candidate import CandidateProfileUpdateRequest
from app.services.analytics_logger import AnalyticsRecorder
from app.services.cache import RedisJsonCache, build_versioned_cache_key
from app.services.candidate_service import CandidateService
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncService
from app.services.health_service import HealthCheckService
from app.services.ingestion import (
    GitHubRepoIngestionPipeline,
    IngestionPipelineFactory,
    ResumeIngestionPipeline,
    SupportingPdfIngestionPipeline,
)
from app.services.public_portfolio_service import build_starter_prompts
from app.services.retrieval import HybridRetriever


class _SampleModel(BaseModel):
    title: str
    score: int


def test_concrete_adapters_satisfy_segregated_domain_protocols() -> None:
    """Verify infrastructure adapters satisfy runtime-checkable segregated ports."""
    s3 = S3StorageService(client=object(), bucket_name="test-bucket")  # type: ignore[arg-type]
    gemini = GeminiService(client=object())
    github = GitHubSyncService()

    assert isinstance(s3, ObjectStoragePort)
    assert isinstance(gemini, EmbeddingPort)
    assert isinstance(gemini, ResumeExtractorPort)
    assert isinstance(gemini, PdfOcrPort)
    assert isinstance(gemini, ChatStreamerPort)
    assert isinstance(gemini, JDSynthesizerPort)
    assert isinstance(github, GitHubProviderPort)

    class _DummyRedis:
        async def get(self, key: str) -> str | None:
            return None

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            return None

    cache = RedisJsonCache(_DummyRedis())  # type: ignore[arg-type]
    assert isinstance(cache, CachePort)

    retriever = HybridRetriever(
        repository=RetrievalRepository(object()),  # type: ignore[arg-type]
        embedder=gemini,
    )
    assert isinstance(retriever, RetrieverPort)


async def test_health_check_service_aggregates_and_isolates_failures() -> None:
    """HealthCheckService returns healthy when all pass and isolates driver errors."""

    class _HealthyStorage:
        async def check_bucket_access(self) -> bool:
            return True

    healthy_checker = HealthCheckService(
        db_probe=lambda: _async_bool(True),
        redis_probe=lambda: _async_bool(True),
        storage_factory=lambda: _HealthyStorage(),  # type: ignore[arg-type,return-value]
    )
    ok_result = await healthy_checker.check_all()
    assert ok_result.is_healthy is True
    assert ok_result.postgres_pgvector is True
    assert ok_result.redis is True
    assert ok_result.s3_bucket is True

    class _FailingStorage:
        async def check_bucket_access(self) -> bool:
            raise ClientError({"Error": {"Code": "NoSuchBucket"}}, "HeadBucket")

    async def _raise_db() -> bool:
        raise OperationalError("SELECT 1", {}, Exception("down"))

    async def _raise_redis() -> bool:
        raise RedisError("connection refused")

    degraded_checker = HealthCheckService(
        db_probe=_raise_db,
        redis_probe=_raise_redis,
        storage_factory=lambda: _FailingStorage(),  # type: ignore[arg-type,return-value]
    )
    degraded_result = await degraded_checker.check_all()
    assert degraded_result.is_healthy is False
    assert degraded_result.postgres_pgvector is False
    assert degraded_result.redis is False
    assert degraded_result.s3_bucket is False


async def _async_bool(value: bool) -> bool:
    return value


async def test_redis_json_cache_roundtrip_and_fail_open_behavior() -> None:
    """RedisJsonCache normalizes keys, round-trips JSON/models, and fails open on errors."""
    cand_id = uuid.uuid4()
    key1 = build_versioned_cache_key("rag", cand_id, 2, "  What   Python skills? ", "all", "p3")
    key2 = build_versioned_cache_key("rag", cand_id, 2, "what python skills?", "all", "p3")
    assert key1 == key2
    assert key1.startswith(f"rag:{cand_id}:v2:all:p3:")

    store: dict[str, str] = {}

    class _FakeRedis:
        async def get(self, key: str) -> str | None:
            return store.get(key)

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            store[key] = value

    cache = RedisJsonCache(_FakeRedis())  # type: ignore[arg-type]
    await cache.set_json(key1, {"answer": "ok"}, 60)
    assert await cache.get_json(key1) == {"answer": "ok"}

    model_key = build_versioned_cache_key("jdfit", cand_id, 2, "Backend role")
    await cache.set_model(model_key, _SampleModel(title="Staff", score=95), 60)
    loaded = await cache.get_model(model_key, _SampleModel)
    assert loaded == _SampleModel(title="Staff", score=95)

    store[key1] = "not-valid-json"
    assert await cache.get_json(key1) is None

    class _BrokenRedis:
        async def get(self, key: str) -> str | None:
            raise RedisError("timeout")

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            raise RedisError("read-only")

    broken = RedisJsonCache(_BrokenRedis())  # type: ignore[arg-type]
    assert await broken.get_json("k") is None
    assert await broken.get_model("k", _SampleModel) is None
    await broken.set_json("k", {"a": 1}, 10)
    await broken.set_model("k", _SampleModel(title="X", score=1), 10)


async def test_analytics_recorder_commits_and_isolates_db_errors() -> None:
    """AnalyticsRecorder commits events and swallows SQLAlchemyError cleanly."""
    recorded: list[Any] = []
    committed = False

    class _FakeSession:
        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def add(self, obj: Any) -> None:
            recorded.append(obj)

        async def commit(self) -> None:
            nonlocal committed
            committed = True

    recorder = AnalyticsRecorder(session_factory=lambda: _FakeSession())  # type: ignore[arg-type]
    await recorder.record(
        candidate_id=uuid.uuid4(),
        event_type="chat_query",
        query_text="Python?",
        was_answered=True,
        latency_ms=42,
        cache_hit=False,
    )
    assert committed is True
    assert len(recorded) == 1
    assert recorded[0].event_type == "chat_query"

    class _FailingSession:
        async def __aenter__(self) -> Self:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        def add(self, obj: Any) -> None:
            return None

        async def commit(self) -> None:
            raise OperationalError("INSERT", {}, Exception("db down"))

    failing_recorder = AnalyticsRecorder(
        session_factory=lambda: _FailingSession()  # type: ignore[arg-type]
    )
    await failing_recorder.record(candidate_id=uuid.uuid4(), event_type="jd_analysis")


def test_ingestion_pipeline_factory_builds_configured_pipelines() -> None:
    """IngestionPipelineFactory builds source-specific pipelines with injected dependencies."""

    def custom_factory() -> None:
        return None

    def custom_decryptor(cipher: str) -> str:
        return f"dec:{cipher}"

    factory = IngestionPipelineFactory(
        session_factory=custom_factory,  # type: ignore[arg-type]
        token_decryptor=custom_decryptor,
    )

    cand_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    resume_pipe = factory.create_resume_pipeline(
        candidate_id=cand_id,
        document_id=doc_id,
        s3_key="r.pdf",
        s3_service=object(),  # type: ignore[arg-type]
        gemini_service=object(),  # type: ignore[arg-type]
    )
    pdf_pipe = factory.create_supporting_pdf_pipeline(
        candidate_id=cand_id,
        document_id=doc_id,
        source_type="research_paper",
        title="Paper",
        s3_key="p.pdf",
        s3_service=object(),  # type: ignore[arg-type]
        gemini_service=object(),  # type: ignore[arg-type]
    )
    gh_pipe = factory.create_github_repo_pipeline(
        candidate_id=cand_id,
        document_id=doc_id,
        repo_full_name="org/repo",
        encrypted_github_token="enc",
        gemini_service=object(),  # type: ignore[arg-type]
        github_service=object(),  # type: ignore[arg-type]
    )

    assert isinstance(resume_pipe, ResumeIngestionPipeline)
    assert isinstance(pdf_pipe, SupportingPdfIngestionPipeline)
    assert isinstance(gh_pipe, GitHubRepoIngestionPipeline)
    assert resume_pipe._session_factory is custom_factory
    assert pdf_pipe._session_factory is custom_factory
    assert gh_pipe._decrypt_token("abc") == "dec:abc"


def test_build_starter_prompts_and_candidate_service_analytics_calculation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify starter prompt generation and CandidateService cache-hit/percentile formatting."""
    candidate = Candidate(
        id=uuid.uuid4(),
        github_id="gh-1",
        github_username="ada",
        slug="ada",
        profile_json={
            "projects": [{"name": "VectorPulse"}],
            "experience": [{"company": "CloudScale"}],
        },
    )
    prompts = build_starter_prompts(candidate)
    assert len(prompts) == 4
    assert "VectorPulse" in prompts[0]
    assert "CloudScale" in prompts[1]

    # Verify slug validation rejects edge hyphens via CandidateProfileUpdateRequest
    with pytest.raises(ValueError, match="hyphen"):
        CandidateProfileUpdateRequest(slug="-bad-slug")


async def test_candidate_service_computes_analytics_metrics_cleanly() -> None:
    """CandidateService computes cache_hit_rate and rounds p50/p95 latencies."""
    service = CandidateService(session=object())  # type: ignore[arg-type]

    async def _fake_summary(_cid: uuid.UUID) -> dict[str, Any]:
        return {
            "profile_views": 12,
            "total_chat_queries": 10,
            "refusal_count": 2,
            "jd_analyses": 4,
            "cache_hits": 3,
            "p50_latency_ms": 123.456,
            "p95_latency_ms": None,
        }

    async def _fake_top(_cid: uuid.UUID) -> list[Any]:
        return []

    async def _fake_gaps(_cid: uuid.UUID) -> list[Any]:
        return []

    service._analytics.fetch_summary = _fake_summary  # type: ignore[method-assign]
    service._analytics.fetch_top_queries = _fake_top  # type: ignore[method-assign]
    service._analytics.fetch_gap_queries = _fake_gaps  # type: ignore[method-assign]

    result = await service.get_analytics(uuid.uuid4())
    assert result.profile_views == 12
    assert result.total_chat_queries == 10
    assert result.cache_hit_rate == 0.3
    assert result.p50_latency_ms == 123.46
    assert result.p95_latency_ms is None


def test_architectural_dependency_boundaries() -> None:
    """Enforce clean dependency direction: no peer-router imports and pure domain layer."""
    app_dir = Path(__file__).resolve().parents[1] / "app"

    public_tree = ast.parse((app_dir / "api" / "public.py").read_text(encoding="utf-8"))
    public_imports = {
        node.module
        for node in ast.walk(public_tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert "app.api.candidate" not in public_imports
    assert "app.api.internal" not in public_imports

    forbidden_domain_prefixes = ("sqlalchemy", "fastapi", "boto3", "botocore", "redis", "google")
    for domain_file in (app_dir / "domain").glob("*.py"):
        tree = ast.parse(domain_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_domain_prefixes), (
                    f"{domain_file.name} leaked infrastructure import: {node.module}"
                )
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_domain_prefixes), (
                        f"{domain_file.name} leaked infrastructure import: {alias.name}"
                    )


def test_normalize_asyncpg_database_url_for_neon_and_postgres() -> None:
    """Standard Neon/Postgres URLs normalize cleanly to asyncpg + ssl=require."""
    from app.core.database import normalize_asyncpg_database_url

    assert (
        normalize_asyncpg_database_url(
            "postgresql://user:pass@ep-cool.neon.tech/neondb?sslmode=require&channel_binding=require"
        )
        == "postgresql+asyncpg://user:pass@ep-cool.neon.tech/neondb?ssl=require"
    )
    assert (
        normalize_asyncpg_database_url("postgres://user:pass@host:5432/db?sslmode=disable")
        == "postgresql+asyncpg://user:pass@host:5432/db"
    )
    assert (
        normalize_asyncpg_database_url("postgresql+asyncpg://u:p@localhost:5432/app")
        == "postgresql+asyncpg://u:p@localhost:5432/app"
    )


async def test_ping_endpoint_and_multi_origin_cors(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /ping returns ok without probing dependencies, and CORS accepts comma-separated origins."""
    from httpx import ASGITransport, AsyncClient

    from app.core.config import get_settings
    from app.main import create_app

    monkeypatch.setenv("FRONTEND_URL", "https://proofolio.duckdns.org, https://demo.vercel.app")
    get_settings.cache_clear()
    try:
        called = False

        class _ExplodingHealthService:
            async def check_all(self) -> Any:
                nonlocal called
                called = True
                raise AssertionError("GET /ping must not invoke dependency health probes")

        test_app = create_app(health_service=_ExplodingHealthService())  # type: ignore[arg-type]
        async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as client:
            ping_res = await client.get(
                "/ping",
                headers={"Origin": "https://proofolio.duckdns.org"},
            )
            assert ping_res.status_code == 200
            assert ping_res.json() == {"status": "ok"}
            assert ping_res.headers.get("access-control-allow-origin") == "https://proofolio.duckdns.org"
            assert called is False
    finally:
        get_settings.cache_clear()
