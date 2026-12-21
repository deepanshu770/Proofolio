"""Tests for standardized backend exception handling, SSE error events, and cleanup guards."""

import json
import types as py_types
import uuid

import httpx
import httpx2
import pymupdf
import pytest
from botocore.exceptions import ClientError
from fastapi import FastAPI
from google.genai.errors import APIError
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError, OperationalError

from app.api.candidate import get_s3_service
from app.api.deps import AuthenticatedCandidate, get_current_candidate
from app.api.middleware import ObservabilityMiddleware
from app.core.database import get_db
from app.core.error_handlers import register_exception_handlers
from app.core.exceptions import ConflictError
from app.models.document import Document
from app.schemas.public import ChatHistoryMessage
from app.services import chat, ingestion
from app.services.gemini import GeminiService
from app.services.github_sync import GitHubSyncError, GitHubSyncService
from app.services.retrieval import RetrievedChunk


def _build_test_pdf() -> bytes:
    """Create a minimal 1-page PDF in memory."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_textbox(pymupdf.Rect(50, 50, 500, 300), "System architecture notes.", fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _build_handler_test_app() -> FastAPI:
    """Create an isolated FastAPI app wired with ObservabilityMiddleware and error handlers."""
    test_app = FastAPI()
    test_app.add_middleware(ObservabilityMiddleware)
    register_exception_handlers(test_app)

    class _ItemPayload(BaseModel):
        name: str
        count: int

    @test_app.get("/app-error")
    async def _app_error():
        raise ConflictError(
            "Slug already taken.",
            internal_message="SECRET_INTERNAL_SQL_DETAILS",
        )

    @test_app.post("/validate")
    async def _validate(payload: _ItemPayload):
        return payload

    @test_app.get("/gemini-429")
    async def _gemini_429():
        raise APIError(429, {"error": {"message": "Quota exceeded for key AIzaSecret"}})

    @test_app.get("/timeout")
    async def _timeout():
        raise TimeoutError("internal upstream host 10.0.1.5 timed out")

    @test_app.get("/s3-error")
    async def _s3_error():
        raise ClientError(
            {"Error": {"Code": "AccessDenied", "Message": "secret-bucket-name denied"}},
            "GetObject",
        )

    @test_app.get("/db-integrity")
    async def _db_integrity():
        raise IntegrityError("INSERT INTO candidates ...", {}, Exception("duplicate key"))

    @test_app.get("/db-down")
    async def _db_down():
        raise OperationalError("SELECT 1 FROM candidates", {}, Exception("connection refused"))

    @test_app.get("/unhandled")
    async def _unhandled():
        raise ZeroDivisionError("sensitive internal divisor")

    return test_app


async def test_global_exception_handlers_return_structured_non_leaky_errors() -> None:
    """All exceptions must return structured ErrorResponse with X-Request-ID and zero secret leaks."""
    test_app = _build_handler_test_app()

    async with AsyncClient(
        transport=ASGITransport(app=test_app, raise_app_exceptions=False),
        base_url="http://test",
    ) as client:
        r_app = await client.get("/app-error", headers={"X-Request-ID": "req-err-1"})
        assert r_app.status_code == 409
        assert r_app.headers["x-request-id"] == "req-err-1"
        body = r_app.json()
        assert body["detail"] == "Slug already taken."
        assert body["error"]["code"] == "conflict"
        assert body["error"]["request_id"] == "req-err-1"
        assert "SECRET_INTERNAL_SQL_DETAILS" not in r_app.text

        r_val = await client.post("/validate", json={"name": "ok", "count": "not-an-int"})
        assert r_val.status_code == 422
        val_body = r_val.json()
        assert val_body["error"]["code"] == "validation_error"
        assert val_body["error"]["errors"][0]["field"] == "count"

        r_gem = await client.get("/gemini-429")
        assert r_gem.status_code == 503
        assert r_gem.json()["error"]["code"] == "ai_rate_limited"
        assert "AIzaSecret" not in r_gem.text

        r_to = await client.get("/timeout")
        assert r_to.status_code == 504
        assert r_to.json()["error"]["code"] == "gateway_timeout"
        assert "10.0.1.5" not in r_to.text

        r_s3 = await client.get("/s3-error")
        assert r_s3.status_code == 502
        assert r_s3.json()["error"]["code"] == "storage_error"
        assert "secret-bucket-name" not in r_s3.text

        r_int = await client.get("/db-integrity")
        assert r_int.status_code == 409
        assert r_int.json()["error"]["code"] == "conflict"
        assert "INSERT INTO" not in r_int.text

        r_db = await client.get("/db-down")
        assert r_db.status_code == 503
        assert r_db.json()["error"]["code"] == "database_unavailable"
        assert "connection refused" not in r_db.text

        r_unhandled = await client.get("/unhandled")
        assert r_unhandled.status_code == 500
        assert r_unhandled.json()["error"]["code"] == "internal_error"
        assert "sensitive internal divisor" not in r_unhandled.text


async def test_github_sync_translates_http_timeouts_and_auth_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GitHubSyncService must map timeouts, 401s, and 429s into typed GitHubSyncError."""
    service = GitHubSyncService(base_url="https://api.github.test")

    class _TimeoutClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def get(self, *args, **kwargs):
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr("app.services.github_sync.httpx.AsyncClient", _TimeoutClient)
    with pytest.raises(GitHubSyncError) as timeout_exc:
        await service.list_repos("gho_dummy")
    assert timeout_exc.value.status_code == 504
    assert timeout_exc.value.error_code == "github_timeout"

    class _StatusClient(_TimeoutClient):
        def __init__(self, status_code: int, headers: dict[str, str] | None = None) -> None:
            self._status_code = status_code
            self._headers = headers or {}

        async def get(self, url: str, **kwargs):
            return httpx.Response(
                self._status_code,
                headers=self._headers,
                json={"message": "error"},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(
        "app.services.github_sync.httpx.AsyncClient",
        lambda *a, **kw: _StatusClient(401),
    )
    with pytest.raises(GitHubSyncError) as auth_exc:
        await service.list_repos("gho_expired")
    assert auth_exc.value.status_code == 401
    assert auth_exc.value.error_code == "github_unauthorized"

    monkeypatch.setattr(
        "app.services.github_sync.httpx.AsyncClient",
        lambda *a, **kw: _StatusClient(403, headers={"x-ratelimit-remaining": "0"}),
    )
    with pytest.raises(GitHubSyncError) as rl_exc:
        await service.list_repos("gho_ratelimited")
    assert rl_exc.value.status_code == 429
    assert rl_exc.value.error_code == "github_rate_limited"


async def test_chat_stream_emits_safe_error_events_and_skips_caching(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mid-stream and timeout failures emit SSE `error` frames without leaking internals or caching."""
    cand_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    class _FakeRedis:
        def __init__(self) -> None:
            self.set_calls: list[tuple[str, str]] = []

        async def get(self, key: str) -> str:
            return "{corrupt-json"

        async def set(self, key: str, val: str, ex: int | None = None) -> None:
            self.set_calls.append((key, val))

    class _DummySessionCtx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return None

    async def _fake_retrieve(**kwargs):
        return [
            RetrievedChunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                source_type="resume",
                section_label="Resume: Experience",
                page_number=1,
                content="Built distributed caching systems.",
                source_url=None,
                cosine_similarity=0.92,
                lexical_rank=0.5,
                rrf_score=0.02,
            )
        ]

    class _PartialFailGemini(GeminiService):
        def __init__(self) -> None:
            super().__init__(client=py_types.SimpleNamespace())

        async def stream_grounded_chat(self, system_prompt: str, user_prompt: str):
            yield "Built distributed caching [C1]"
            raise TimeoutError("internal Gemini socket 192.168.1.99 failed")

    fake_redis = _FakeRedis()
    monkeypatch.setattr(chat, "AsyncSessionLocal", lambda: _DummySessionCtx())
    monkeypatch.setattr(chat, "hybrid_retrieve", _fake_retrieve)

    frames = [
        frame
        async for frame in chat.stream_rag_chat_events(
            candidate_id=cand_id,
            index_version=1,
            query="Tell me about caching",
            gemini_service=_PartialFailGemini(),
            redis_client=fake_redis,  # type: ignore[arg-type]
            log_analytics=False,
        )
    ]

    parsed = []
    for block in frames:
        ev = ""
        data = ""
        for line in block.strip().splitlines():
            if line.startswith("event:"):
                ev = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if ev and data:
            parsed.append((ev, json.loads(data)))

    event_names = [name for name, _ in parsed]
    assert "citations" in event_names
    assert "token" in event_names
    assert "error" in event_names
    assert event_names[-1] == "done"

    err_payload = next(data for name, data in parsed if name == "error")
    assert err_payload["code"] == "gateway_timeout"
    assert err_payload["partial"] is True
    assert "192.168.1.99" not in err_payload["message"]
    assert fake_redis.set_calls == []


async def test_upload_supporting_pdf_cleans_up_s3_if_db_commit_fails() -> None:
    """If DB commit fails after S3 upload, the uploaded S3 object must be deleted."""
    from app.main import app

    cand_id = uuid.uuid4()

    class _TrackingS3:
        def __init__(self) -> None:
            self.uploaded: list[str] = []
            self.deleted: list[str] = []

        async def upload_bytes(self, key: str, data: bytes, content_type: str = "application/pdf"):
            self.uploaded.append(key)
            return key

        async def delete_object(self, key: str) -> None:
            self.deleted.append(key)

    class _FailingDB:
        def add(self, obj) -> None:
            return None

        async def commit(self) -> None:
            raise OperationalError("INSERT INTO documents", {}, Exception("db connection lost"))

        async def rollback(self) -> None:
            return None

    tracking_s3 = _TrackingS3()

    async def _override_db():
        yield _FailingDB()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_s3_service] = lambda: tracking_s3
    app.dependency_overrides[get_current_candidate] = lambda: AuthenticatedCandidate(
        candidate_id=cand_id, slug="cleanup-test"
    )

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client:
            resp = await client.post(
                "/api/candidate/documents/pdf",
                data={"source_type": "research_paper", "title": "Test Paper"},
                files={"file": ("paper.pdf", _build_test_pdf(), "application/pdf")},
            )
        assert resp.status_code == 503
        assert resp.json()["error"]["code"] == "database_unavailable"
        assert len(tracking_s3.uploaded) == 1
        assert tracking_s3.deleted == tracking_s3.uploaded
    finally:
        app.dependency_overrides.clear()


async def test_ingestion_marks_document_failed_on_unexpected_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unexpected errors in background ingestion must never leave a document stuck in 'parsing'."""
    cand_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    doc_row = Document(
        id=doc_id,
        candidate_id=cand_id,
        source_type="research_paper",
        title="Broken Paper",
        s3_key="k1",
        status="queued",
    )

    class _MockResult:
        def __init__(self, row) -> None:
            self._row = row

        def scalar_one_or_none(self):
            return self._row

    class _MockSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def execute(self, stmt):
            return _MockResult(doc_row)

        async def commit(self):
            return None

    class _BrokenS3:
        async def download_bytes(self, key: str) -> bytes:
            raise ZeroDivisionError("unexpected internal crash")

    monkeypatch.setattr(ingestion, "AsyncSessionLocal", lambda: _MockSession())

    await ingestion.ingest_pdf_document(
        candidate_id=cand_id,
        document_id=doc_id,
        source_type="research_paper",
        title="Broken Paper",
        s3_key="k1",
        s3_service=_BrokenS3(),  # type: ignore[arg-type]
    )

    assert doc_row.status == "failed"
    assert doc_row.error_message == "Unexpected processing error. Please retry or re-upload the document."
    assert "ZeroDivisionError" not in (doc_row.error_message or "")


async def test_chat_stream_reports_free_tier_unavailable_and_stops(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Gemini models fail with 429/503/httpx2.ReadTimeout, emit free-tier error and stop."""
    cand_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()

    class _FakeRedis:
        async def get(self, key: str) -> str | None:
            return None

        async def set(self, key: str, val: str, ex: int | None = None) -> None:
            return None

    class _DummySessionCtx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return None

    async def _fake_retrieve(**kwargs):
        return [
            RetrievedChunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                source_type="resume",
                section_label="Resume: Education",
                page_number=1,
                content="MCA at MANIT Bhopal.",
                source_url=None,
                cosine_similarity=0.91,
                lexical_rank=0.4,
                rrf_score=0.02,
            )
        ]

    monkeypatch.setattr(chat, "AsyncSessionLocal", lambda: _DummySessionCtx())
    monkeypatch.setattr(chat, "hybrid_retrieve", _fake_retrieve)

    for exc, expected_code in (
        (httpx2.ReadTimeout("slow"), "gateway_timeout"),
        (APIError(429, {"error": {"message": "Free tier quota exceeded"}}), "ai_rate_limited"),
        (APIError(503, {"error": {"message": "High demand"}}), "ai_service_unavailable"),
    ):
        class _FailingGemini(GeminiService):
            def __init__(self, failure: Exception = exc) -> None:
                super().__init__(client=py_types.SimpleNamespace())
                self._failure = failure

            async def stream_grounded_chat(self, system_prompt: str, user_prompt: str):
                raise self._failure
                yield ""  # pragma: no cover

        frames = [
            frame
            async for frame in chat.stream_rag_chat_events(
                candidate_id=cand_id,
                index_version=1,
                query="What is the education?",
                gemini_service=_FailingGemini(),
                redis_client=_FakeRedis(),  # type: ignore[arg-type]
                log_analytics=False,
            )
        ]

        parsed = []
        for block in frames:
            ev = ""
            data = ""
            for line in block.strip().splitlines():
                if line.startswith("event:"):
                    ev = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data = line.split(":", 1)[1].strip()
            if ev and data:
                parsed.append((ev, json.loads(data)))

        assert [name for name, _ in parsed] == ["citations", "error", "done"]
        err_payload = parsed[1][1]
        assert err_payload["code"] == expected_code
        assert err_payload["partial"] is False
        assert "free-tier" in err_payload["message"].lower()
        assert "not responding" in err_payload["message"].lower()
        assert parsed[2][1]["answered"] is False


async def test_chat_stream_passes_bounded_history_and_retrieves_with_latest_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Multi-turn history is compacted and prompted, while retrieval uses only the latest query."""
    cand_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    seen_retrieval_queries: list[str] = []
    seen_prompts: list[str] = []
    store: dict[str, str] = {}

    class _FakeRedis:
        async def get(self, key: str) -> str | None:
            return store.get(key)

        async def set(self, key: str, val: str, ex: int | None = None) -> None:
            store[key] = val

    class _DummySessionCtx:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return None

    async def _fake_retrieve(**kwargs):
        seen_retrieval_queries.append(kwargs["query"])
        return [
            RetrievedChunk(
                chunk_id=chunk_id,
                document_id=doc_id,
                source_type="github_markdown",
                section_label="GitHub: ada/PrimeDeal/README.md",
                page_number=None,
                content="PrimeDeal uses Terraform, AWS EC2, RDS MySQL, and GitHub Actions.",
                source_url="https://github.com/ada/PrimeDeal",
                cosine_similarity=0.89,
                lexical_rank=0.6,
                rrf_score=0.03,
            )
        ]

    class _CapturingGemini(GeminiService):
        def __init__(self) -> None:
            super().__init__(client=py_types.SimpleNamespace())

        async def stream_grounded_chat(self, system_prompt: str, user_prompt: str):
            seen_prompts.append(user_prompt)
            yield "PrimeDeal deploys on AWS EC2 and RDS [C1]."

    monkeypatch.setattr(chat, "AsyncSessionLocal", lambda: _DummySessionCtx())
    monkeypatch.setattr(chat, "hybrid_retrieve", _fake_retrieve)

    long_history = [
        ChatHistoryMessage(role="user", content=f"Turn {i} " + ("detail " * 80))
        if i % 2 == 0
        else ChatHistoryMessage(role="assistant", content=f"Reply {i} [C1] " + ("info " * 80))
        for i in range(10)
    ]

    frames = [
        frame
        async for frame in chat.stream_rag_chat_events(
            candidate_id=cand_id,
            index_version=1,
            query="What AWS services does it use?",
            history=long_history,
            gemini_service=_CapturingGemini(),
            redis_client=_FakeRedis(),  # type: ignore[arg-type]
            log_analytics=False,
        )
    ]

    assert seen_retrieval_queries == ["What AWS services does it use?"]
    assert len(seen_prompts) == 1
    prompt = seen_prompts[0]
    assert "[CONVERSATION_HISTORY]" in prompt
    assert "Turn 0" not in prompt
    assert "Reply 9" in prompt
    assert "[C1]" not in prompt.split("[CONVERSATION_HISTORY]")[1].split("[/CONVERSATION_HISTORY]")[0]
    assert len(prompt.split("[CONVERSATION_HISTORY]")[1].split("[/CONVERSATION_HISTORY]")[0]) <= (
        chat.MAX_HISTORY_TOTAL_CHARS + 200
    )
    assert any('"answered": true' in f for f in frames)

    key_no_hist = chat.build_chat_cache_key(cand_id, 1, "all", "What AWS services does it use?")
    key_with_hist = chat.build_chat_cache_key(
        cand_id, 1, "all", "What AWS services does it use?", long_history
    )
    assert key_no_hist != key_with_hist
