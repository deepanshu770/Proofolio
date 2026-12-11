"""Unit tests proving resume replacement preserves previous data until parsing succeeds."""

import types as py_types
import uuid
from typing import Any, Self

import pymupdf
import pytest
from google.genai.errors import APIError
from sqlalchemy.sql.dml import Delete, Update
from sqlalchemy.sql.selectable import Select

from app.models.candidate import Candidate
from app.models.chunk import Chunk
from app.models.document import Document
from app.schemas.portfolio import CandidatePortfolioSchema
from app.services import ingestion
from app.services.gemini import GeminiService
from app.services.ingestion import (
    ResumeAlreadyParsingError,
    delete_document_and_cascade,
    ingest_resume_document,
    queue_resume_document,
)


def _build_simple_resume_pdf(text: str) -> bytes:
    """Build a minimal 1-page valid PDF in memory via PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_textbox(pymupdf.Rect(50, 50, 560, 740), text, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class _InMemoryS3:
    """In-memory S3StorageService double tracking stored and deleted keys."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.deleted_keys: list[str] = []

    async def upload_bytes(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        self.objects[key] = data
        return key

    async def download_bytes(self, key: str) -> bytes:
        if key not in self.objects:
            raise FileNotFoundError(key)
        return self.objects[key]

    async def delete_object(self, key: str) -> None:
        self.deleted_keys.append(key)
        self.objects.pop(key, None)


class _ScalarResult:
    """Minimal SQLAlchemy Result stand-in."""

    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalar_one_or_none(self) -> Any:
        return self._rows[0] if self._rows else None

    def scalars(self) -> "_ScalarResult":
        return self

    def all(self) -> list[Any]:
        return list(self._rows)


class _InMemoryStore:
    """In-memory store backing Candidate, Document, and Chunk rows for unit tests."""

    def __init__(self) -> None:
        self.candidates: dict[uuid.UUID, Candidate] = {}
        self.documents: dict[uuid.UUID, Document] = {}
        self.chunks: dict[uuid.UUID, Chunk] = {}


def _extract_eq_and_in_filters(where_clauses: tuple[Any, ...]) -> dict[str, Any]:
    """Extract simple column predicates (`==`, `!=`, `IN`) from SQLAlchemy binary expressions."""
    filters: list[tuple[str, str, Any]] = []

    def _visit(expr: Any) -> None:
        operator_name = getattr(getattr(expr, "operator", None), "__name__", "")
        if operator_name == "and_":
            for clause in expr.clauses:
                _visit(clause)
            return
        left = getattr(expr, "left", None)
        right = getattr(expr, "right", None)
        col_name = getattr(left, "name", None)
        val = getattr(right, "value", None)
        if col_name is None:
            return
        if operator_name == "eq":
            filters.append((col_name, "eq", val))
        elif operator_name == "ne":
            filters.append((col_name, "ne", val))
        elif operator_name in ("in_op", "in"):
            filters.append((col_name, "in", set(val or [])))

    for clause in where_clauses:
        _visit(clause)
    return {"predicates": filters}


def _matches(obj: Any, predicates: list[tuple[str, str, Any]]) -> bool:
    for col, op, expected in predicates:
        actual = getattr(obj, col)
        if op == "eq" and actual != expected:
            return False
        if op == "ne" and actual == expected:
            return False
        if op == "in" and actual not in expected:
            return False
    return True


class _FakeAsyncSession:
    """Lightweight AsyncSession double executing against `_InMemoryStore`."""

    def __init__(self, store: _InMemoryStore) -> None:
        self._store = store

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None

    def add(self, obj: Any) -> None:
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        if isinstance(obj, Candidate):
            self._store.candidates[obj.id] = obj
        elif isinstance(obj, Document):
            self._store.documents[obj.id] = obj
        elif isinstance(obj, Chunk):
            self._store.chunks[obj.id] = obj

    async def delete(self, obj: Any) -> None:
        if isinstance(obj, Document):
            self._store.documents.pop(obj.id, None)
        elif isinstance(obj, Chunk):
            self._store.chunks.pop(obj.id, None)

    async def flush(self) -> None:
        return None

    async def commit(self) -> None:
        return None

    async def execute(self, stmt: Any) -> _ScalarResult:
        if isinstance(stmt, Select):
            col_desc = stmt.column_descriptions[0]
            entity = col_desc["entity"]
            expr = col_desc["expr"]
            predicates = _extract_eq_and_in_filters(stmt._where_criteria)["predicates"]
            if entity is Candidate:
                rows = [c for c in self._store.candidates.values() if _matches(c, predicates)]
            elif entity is Document:
                rows = [d for d in self._store.documents.values() if _matches(d, predicates)]
            elif entity is Chunk:
                rows = [ch for ch in self._store.chunks.values() if _matches(ch, predicates)]
            else:
                rows = []

            if stmt._limit_clause is not None:
                limit_val = getattr(stmt._limit_clause, "value", None)
                if isinstance(limit_val, int):
                    rows = rows[:limit_val]

            # Handle `select(Model.id)` vs `select(Model)`
            if getattr(expr, "name", None) == "id":
                return _ScalarResult([r.id for r in rows])
            return _ScalarResult(rows)

        if isinstance(stmt, Delete):
            table_name = stmt.table.name
            predicates = _extract_eq_and_in_filters(stmt._where_criteria)["predicates"]
            if table_name == "chunks":
                to_delete = [
                    cid for cid, ch in self._store.chunks.items() if _matches(ch, predicates)
                ]
                for cid in to_delete:
                    self._store.chunks.pop(cid, None)
            elif table_name == "documents":
                to_delete = [
                    did for did, doc in self._store.documents.items() if _matches(doc, predicates)
                ]
                for did in to_delete:
                    self._store.documents.pop(did, None)
            return _ScalarResult([])

        if isinstance(stmt, Update):
            table_name = stmt.table.name
            predicates = _extract_eq_and_in_filters(stmt._where_criteria)["predicates"]
            if table_name == "candidates":
                for cand in self._store.candidates.values():
                    if not _matches(cand, predicates):
                        continue
                    for col_elem, val_elem in stmt._values.items():
                        col_name = col_elem.name if hasattr(col_elem, "name") else str(col_elem)
                        if col_name == "index_version":
                            cand.index_version += 1
                        else:
                            setattr(cand, col_name, getattr(val_elem, "value", val_elem))
            return _ScalarResult([])

        raise AssertionError(f"Unsupported SQLAlchemy statement in test double: {type(stmt)}")


def _make_gemini_client(
    *,
    full_name: str = "Ada Lovelace",
    fail_generate: Exception | None = None,
    fail_embed: Exception | None = None,
) -> Any:
    async def _generate_content(model: str, contents: Any, config: Any) -> object:
        if fail_generate is not None:
            raise fail_generate
        schema = CandidatePortfolioSchema(
            full_name=full_name,
            headline="Staff Engineer",
            summary=f"Portfolio for {full_name}",
            skill_groups=[{"domain": "Backend", "skills": ["Python", "PostgreSQL"]}],
            experience=[
                {
                    "company": "Acme",
                    "role": "Senior Engineer",
                    "period": "2022-2026",
                    "highlights": ["Built resilient ingestion pipelines"],
                    "technologies": ["FastAPI"],
                }
            ],
        )
        return py_types.SimpleNamespace(text=schema.model_dump_json(), parsed=None)

    async def _embed_content(model: str, contents: str, config: Any) -> object:
        if fail_embed is not None:
            raise fail_embed
        return py_types.SimpleNamespace(
            embeddings=[py_types.SimpleNamespace(values=[0.01] * config.output_dimensionality)]
        )

    return py_types.SimpleNamespace(
        aio=py_types.SimpleNamespace(
            models=py_types.SimpleNamespace(
                generate_content=_generate_content,
                embed_content=_embed_content,
            )
        )
    )


async def test_failed_resume_replacement_preserves_previous_resume_until_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Gemini fails (503) during replacement, old resume doc, chunks, S3, and profile stay intact."""
    store = _InMemoryStore()
    s3 = _InMemoryS3()
    monkeypatch.setattr(ingestion, "AsyncSessionLocal", lambda: _FakeAsyncSession(store))

    cand_id = uuid.uuid4()
    store.candidates[cand_id] = Candidate(
        id=cand_id,
        github_id="gh-1",
        github_username="ada",
        slug="ada",
        profile_json={},
        index_version=1,
    )

    # 1. Initial resume upload + successful parse
    v1_id = uuid.uuid4()
    v1_key = f"candidates/{cand_id}/resume/{v1_id}.pdf"
    v1_bytes = _build_simple_resume_pdf("Ada Lovelace\nStaff Engineer at Acme\nBuilt Python APIs.")
    await s3.upload_bytes(v1_key, v1_bytes)

    async with _FakeAsyncSession(store) as session:
        cleaned = await queue_resume_document(session, cand_id, v1_id, v1_key, "resume-v1.pdf")
        assert cleaned == []

    await ingest_resume_document(
        candidate_id=cand_id,
        document_id=v1_id,
        s3_key=v1_key,
        content_type="application/pdf",
        filename="resume-v1.pdf",
        gemini_service=GeminiService(client=_make_gemini_client(full_name="Ada v1")),
        s3_service=s3,  # type: ignore[arg-type]
    )

    assert store.documents[v1_id].status == "indexed"
    assert store.candidates[cand_id].profile_json["full_name"] == "Ada v1"
    assert store.candidates[cand_id].index_version == 2
    v1_chunk_ids = {cid for cid, ch in store.chunks.items() if ch.document_id == v1_id}
    assert len(v1_chunk_ids) >= 1
    assert v1_key in s3.objects

    # 2. Replacement upload when Gemini returns 503 Temporarily Unavailable during extraction
    v2_id = uuid.uuid4()
    v2_key = f"candidates/{cand_id}/resume/{v2_id}.pdf"
    v2_bytes = _build_simple_resume_pdf("Ada Lovelace v2\nPrincipal Engineer.")
    await s3.upload_bytes(v2_key, v2_bytes)

    async with _FakeAsyncSession(store) as session:
        cleaned = await queue_resume_document(session, cand_id, v2_id, v2_key, "resume-v2.pdf")
        assert cleaned == []

    # Even while queued (before worker runs), old resume data must remain intact
    assert v1_id in store.documents
    assert store.documents[v1_id].status == "indexed"
    assert store.candidates[cand_id].profile_json["full_name"] == "Ada v1"
    assert set(store.chunks.keys()) == v1_chunk_ids
    assert v1_key in s3.objects

    unavailable_err = APIError(503, {"error": {"message": "Model is temporarily unavailable"}})
    await ingest_resume_document(
        candidate_id=cand_id,
        document_id=v2_id,
        s3_key=v2_key,
        content_type="application/pdf",
        filename="resume-v2.pdf",
        gemini_service=GeminiService(client=_make_gemini_client(fail_generate=unavailable_err)),
        s3_service=s3,  # type: ignore[arg-type]
    )

    # v2 failed, and ALL v1 data MUST still be completely preserved
    assert store.documents[v2_id].status == "failed"
    assert "503" in (store.documents[v2_id].error_message or "")
    assert store.documents[v1_id].status == "indexed"
    assert store.candidates[cand_id].profile_json["full_name"] == "Ada v1"
    assert store.candidates[cand_id].index_version == 2
    assert set(store.chunks.keys()) == v1_chunk_ids
    assert v1_key in s3.objects

    # 3. Also verify failure during embedding preserves v1 data
    v3_id = uuid.uuid4()
    v3_key = f"candidates/{cand_id}/resume/{v3_id}.pdf"
    await s3.upload_bytes(v3_key, v2_bytes)

    async with _FakeAsyncSession(store) as session:
        cleaned = await queue_resume_document(session, cand_id, v3_id, v3_key, "resume-v3.pdf")
        # Previous failed attempt (v2) is cleaned up, while indexed v1 stays untouched
        assert cleaned == [v2_key]
    assert v2_id not in store.documents
    assert v1_id in store.documents

    await ingest_resume_document(
        candidate_id=cand_id,
        document_id=v3_id,
        s3_key=v3_key,
        content_type="application/pdf",
        filename="resume-v3.pdf",
        gemini_service=GeminiService(client=_make_gemini_client(fail_embed=unavailable_err)),
        s3_service=s3,  # type: ignore[arg-type]
    )

    assert store.documents[v3_id].status == "failed"
    assert store.documents[v1_id].status == "indexed"
    assert store.candidates[cand_id].profile_json["full_name"] == "Ada v1"
    assert store.candidates[cand_id].index_version == 2
    assert set(store.chunks.keys()) == v1_chunk_ids
    assert v1_key in s3.objects

    # 4. Retry succeeds -> old v1 data (doc, chunks, S3) and stale failed v3 are replaced by v4
    v4_id = uuid.uuid4()
    v4_key = f"candidates/{cand_id}/resume/{v4_id}.pdf"
    v4_bytes = _build_simple_resume_pdf("Ada v4\nDistinguished Engineer.")
    await s3.upload_bytes(v4_key, v4_bytes)

    async with _FakeAsyncSession(store) as session:
        cleaned = await queue_resume_document(session, cand_id, v4_id, v4_key, "resume-v4.pdf")
        assert cleaned == [v3_key]

    await ingest_resume_document(
        candidate_id=cand_id,
        document_id=v4_id,
        s3_key=v4_key,
        content_type="application/pdf",
        filename="resume-v4.pdf",
        gemini_service=GeminiService(client=_make_gemini_client(full_name="Ada v4")),
        s3_service=s3,  # type: ignore[arg-type]
    )

    assert list(store.documents.keys()) == [v4_id]
    assert store.documents[v4_id].status == "indexed"
    assert store.candidates[cand_id].profile_json["full_name"] == "Ada v4"
    assert store.candidates[cand_id].index_version == 3
    assert all(ch.document_id == v4_id for ch in store.chunks.values())
    assert not any(cid in store.chunks for cid in v1_chunk_ids)
    assert v1_key not in s3.objects
    assert v4_key in s3.objects


async def test_queue_rejects_in_flight_parse_and_delete_checks_indexed_status() -> None:
    """Concurrent resume parse is rejected, and deleting a failed attempt keeps indexed profile_json."""
    store = _InMemoryStore()
    s3 = _InMemoryS3()
    cand_id = uuid.uuid4()
    store.candidates[cand_id] = Candidate(
        id=cand_id,
        github_id="gh-2",
        github_username="grace",
        slug="grace",
        profile_json={"full_name": "Grace Hopper"},
        index_version=4,
    )

    indexed_id = uuid.uuid4()
    failed_id = uuid.uuid4()
    store.documents[indexed_id] = Document(
        id=indexed_id,
        candidate_id=cand_id,
        source_type="resume",
        title="grace-v1.pdf",
        s3_key="k1",
        status="indexed",
    )
    store.documents[failed_id] = Document(
        id=failed_id,
        candidate_id=cand_id,
        source_type="resume",
        title="grace-v2-failed.pdf",
        s3_key="k2",
        status="failed",
    )
    await s3.upload_bytes("k1", b"%PDF-1.7 old")
    await s3.upload_bytes("k2", b"%PDF-1.7 fail")

    # Deleting the failed resume must NOT clear profile_json while indexed resume remains
    async with _FakeAsyncSession(store) as session:
        await delete_document_and_cascade(session, cand_id, failed_id, s3_service=s3)  # type: ignore[arg-type]
    assert store.candidates[cand_id].profile_json == {"full_name": "Grace Hopper"}
    assert "k2" not in s3.objects
    assert "k1" in s3.objects

    # If a resume is currently parsing, queuing another must raise ResumeAlreadyParsingError
    store.documents[indexed_id].status = "parsing"
    async with _FakeAsyncSession(store) as session:
        with pytest.raises(ResumeAlreadyParsingError):
            await queue_resume_document(session, cand_id, uuid.uuid4(), "k3", "grace-v3.pdf")


async def test_upload_resume_endpoint_preserves_old_resume_on_gemini_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """HTTP POST /api/candidate/documents/resume keeps old resume when Gemini returns 503."""
    from httpx import ASGITransport, AsyncClient

    from app.api.candidate import get_gemini_service, get_s3_service
    from app.api.deps import AuthenticatedCandidate, get_current_candidate
    from app.core.database import get_db
    from app.main import app

    store = _InMemoryStore()
    s3 = _InMemoryS3()
    cand_id = uuid.uuid4()
    store.candidates[cand_id] = Candidate(
        id=cand_id,
        github_id="gh-http-1",
        github_username="linus",
        slug="linus",
        profile_json={},
        index_version=1,
    )

    monkeypatch.setattr(ingestion, "AsyncSessionLocal", lambda: _FakeAsyncSession(store))

    async def _override_db():
        yield _FakeAsyncSession(store)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_s3_service] = lambda: s3
    app.dependency_overrides[get_current_candidate] = lambda: AuthenticatedCandidate(
        candidate_id=cand_id, slug="linus"
    )

    try:
        pdf_v1 = _build_simple_resume_pdf("Linus Torvalds\nLinux Kernel Creator.")
        pdf_v2 = _build_simple_resume_pdf("Linus Torvalds\nUpdated Resume.")
        unavailable_err = APIError(503, {"error": {"message": "Temporarily unavailable"}})

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # 1. Upload initial resume with working Gemini
            app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
                client=_make_gemini_client(full_name="Linus v1")
            )
            r1 = await client.post(
                "/api/candidate/documents/resume",
                files={"file": ("linus-v1.pdf", pdf_v1, "application/pdf")},
            )
            assert r1.status_code == 202, r1.text
            v1_id = uuid.UUID(r1.json()["document_id"])
            v1_key = store.documents[v1_id].s3_key
            assert store.documents[v1_id].status == "indexed"
            assert store.candidates[cand_id].profile_json["full_name"] == "Linus v1"

            # 2. Replace with Gemini 503 -> v1 remains indexed, v2 marked failed
            app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
                client=_make_gemini_client(fail_generate=unavailable_err)
            )
            r2 = await client.post(
                "/api/candidate/documents/resume",
                files={"file": ("linus-v2.pdf", pdf_v2, "application/pdf")},
            )
            assert r2.status_code == 202, r2.text
            v2_id = uuid.UUID(r2.json()["document_id"])
            assert store.documents[v2_id].status == "failed"
            assert store.documents[v1_id].status == "indexed"
            assert store.candidates[cand_id].profile_json["full_name"] == "Linus v1"
            assert v1_key in s3.objects

            # 3. Replace with working Gemini -> v1 & v2 cleaned up, v3 active
            app.dependency_overrides[get_gemini_service] = lambda: GeminiService(
                client=_make_gemini_client(full_name="Linus v3")
            )
            r3 = await client.post(
                "/api/candidate/documents/resume",
                files={"file": ("linus-v3.pdf", pdf_v2, "application/pdf")},
            )
            assert r3.status_code == 202, r3.text
            v3_id = uuid.UUID(r3.json()["document_id"])
            assert list(store.documents.keys()) == [v3_id]
            assert store.documents[v3_id].status == "indexed"
            assert store.candidates[cand_id].profile_json["full_name"] == "Linus v3"
            assert v1_key not in s3.objects
    finally:
        app.dependency_overrides.clear()
