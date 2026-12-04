import json
import math
import types as py_types
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update

from app.api.candidate import get_gemini_service, get_s3_service
from app.core.database import AsyncSessionLocal, engine
from app.core.redis_client import close_redis_client, get_redis_client
from app.core.security import create_access_jwt
from app.main import app
from app.models.analytics_event import AnalyticsEvent
from app.models.candidate import Candidate
from app.models.chunk import Chunk
from app.models.document import Document
from app.schemas.jd import (
    CitationRef,
    InterviewQuestion,
    JDFitResponse,
    JDRequirementsExtraction,
    MissingGap,
    RequirementEvidence,
)
from app.services.chat import REFUSAL_MESSAGE, _filter_invalid_citations
from app.services.gemini import GeminiService
from app.services.retrieval import hybrid_retrieve


@pytest.fixture(scope="session", autouse=True)
async def cleanup_pools():
    """Dispose database and Redis pools cleanly at session end."""
    yield
    await close_redis_client()
    await engine.dispose()


def _unit_vec(primary_idx: int, secondary_idx: int | None = None, secondary_weight: float = 0.0) -> list[float]:
    vec = [0.0] * 768
    vec[primary_idx] = 1.0
    if secondary_idx is not None:
        vec[secondary_idx] = secondary_weight
    norm = math.sqrt(sum(v * v for v in vec))
    return [v / norm for v in vec]


def _parse_sse_events(raw_body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_body.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = ""
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        if event_name and data_line:
            events.append((event_name, json.loads(data_line)))
    return events


class _FakeRAGGeminiService(GeminiService):
    """Deterministic GeminiService double for Milestone 3 retrieval, chat, and JD Fit tests."""

    def __init__(self, query_vectors: dict[str, list[float]] | None = None) -> None:
        super().__init__(client=py_types.SimpleNamespace())
        self.query_vectors = query_vectors or {}
        self.stream_call_count = 0
        self.jd_extract_count = 0
        self.jd_synth_count = 0

    async def embed_query(self, query: str) -> list[float]:
        lowered = query.lower()
        for key, vec in self.query_vectors.items():
            if key in lowered:
                return vec
        if "quantum cobol" in lowered:
            return _unit_vec(700)
        return _unit_vec(0)

    async def stream_grounded_chat(self, system_prompt: str, user_prompt: str):
        self.stream_call_count += 1
        assert "untrusted candidate data" in system_prompt.lower()
        # Include one valid [C1] citation and one fabricated [C99] to verify stream filtering
        yield "The candidate built high-throughput systems using PGVECTOR_HNSW [C"
        yield "1] and achieved 38ms p95 latency [C99]."

    async def extract_jd_requirements(self, job_description: str) -> JDRequirementsExtraction:
        self.jd_extract_count += 1
        return JDRequirementsExtraction(
            role_title="Senior Distributed AI Engineer",
            must_have_requirements=["PostgreSQL pgvector indexing", "Fastify API services"],
            nice_to_have_requirements=["Kubernetes operator experience"],
        )

    async def synthesize_jd_fit(self, system_prompt: str, evidence_prompt: str) -> JDFitResponse:
        self.jd_synth_count += 1
        # Extract first real chunk_id from evidence prompt
        marker = 'chunk_id="'
        chunk_ids: list[str] = []
        pos = 0
        while True:
            idx = evidence_prompt.find(marker, pos)
            if idx == -1:
                break
            start = idx + len(marker)
            end = evidence_prompt.find('"', start)
            chunk_ids.append(evidence_prompt[start:end])
            pos = end

        real_cid = chunk_ids[0] if chunk_ids else str(uuid.uuid4())
        fake_cid = str(uuid.uuid4())
        return JDFitResponse(
            role_title="Senior Distributed AI Engineer",
            overall_summary="Strong match on pgvector hybrid search and backend performance.",
            strong_evidence=[
                RequirementEvidence(
                    requirement="PostgreSQL pgvector indexing",
                    verdict="strong",
                    explanation="Implemented PGVECTOR_HNSW cosine search with RRF fusion.",
                    citations=[
                        CitationRef(chunk_id=real_cid, section_label="ignored-will-be-overwritten"),
                        CitationRef(chunk_id=fake_cid, section_label="hallucinated"),
                    ],
                )
            ],
            partial_evidence=[],
            missing_gaps=[
                MissingGap(
                    requirement="Kubernetes operator experience",
                    reason_missing="No verified evidence of custom Kubernetes operators.",
                )
            ],
            interview_questions=[
                InterviewQuestion(
                    question="How did you tune PGVECTOR_HNSW and RRF weights?",
                    anchored_project_or_paper="ProofFolio Hybrid Search",
                    what_to_listen_for="Recall vs latency tradeoffs and candidate_id filtering.",
                    citations=[CitationRef(chunk_id=real_cid, section_label="")],
                )
            ],
            markdown_export="# JD Fit Report\n\n- Strong match on pgvector indexing.",
        )


class _FakeS3Service:
    def generate_presigned_download_url(self, key: str, expires_in: int = 900) -> str:
        return f"http://localhost:9000/prooffolio-docs/{key}?X-Amz-Expires={expires_in}"


async def _seed_two_tenants() -> tuple[uuid.UUID, str, uuid.UUID, str, uuid.UUID, uuid.UUID]:
    cand_a_id = uuid.uuid4()
    cand_b_id = uuid.uuid4()
    slug_a = f"rag-a-{uuid.uuid4().hex[:8]}"
    slug_b = f"rag-b-{uuid.uuid4().hex[:8]}"

    doc_a_id = uuid.uuid4()
    doc_b_id = uuid.uuid4()
    chunk_a1_id = uuid.uuid4()
    chunk_a2_id = uuid.uuid4()

    async with AsyncSessionLocal() as session:
        session.add_all(
            [
                Candidate(
                    id=cand_a_id,
                    github_id=f"gh-a-{uuid.uuid4().hex[:8]}",
                    github_username=slug_a,
                    slug=slug_a,
                    is_published=True,
                    profile_json={
                        "full_name": "Ada Lovelace",
                        "headline": "Staff AI Systems Engineer",
                        "summary": "Hybrid RAG and distributed systems.",
                        "projects": [{"name": "ProofFolio Engine", "tagline": "Hybrid RAG"}],
                        "experience": [{"company": "Agenty", "role": "Staff Engineer", "period": "2024"}],
                    },
                ),
                Candidate(
                    id=cand_b_id,
                    github_id=f"gh-b-{uuid.uuid4().hex[:8]}",
                    github_username=slug_b,
                    slug=slug_b,
                    is_published=False,
                ),
            ]
        )
        await session.flush()

        session.add_all(
            [
                Document(
                    id=doc_a_id,
                    candidate_id=cand_a_id,
                    source_type="architecture_doc",
                    title="Hybrid Search Design",
                    s3_key=f"candidates/{cand_a_id}/architecture_doc/{doc_a_id}.pdf",
                    status="indexed",
                ),
                Document(
                    id=doc_b_id,
                    candidate_id=cand_b_id,
                    source_type="resume",
                    title="Tenant B Secret Resume",
                    status="indexed",
                ),
            ]
        )
        await session.flush()

        session.add_all(
            [
                # A1: Semantic match on dim 0, no exact identifier
                Chunk(
                    id=chunk_a1_id,
                    candidate_id=cand_a_id,
                    document_id=doc_a_id,
                    source_type="architecture_doc",
                    section_label="Hybrid Search Design, p.1",
                    page_number=1,
                    content="Implemented dense semantic search using vector embeddings in PostgreSQL.",
                    token_count=12,
                    embedding=_unit_vec(0),
                ),
                # A2: Slightly lower vector similarity (0.95 vs 1.0) but exact PGVECTOR_HNSW + Fastify token
                Chunk(
                    id=chunk_a2_id,
                    candidate_id=cand_a_id,
                    document_id=doc_a_id,
                    source_type="architecture_doc",
                    section_label="Hybrid Search Design, p.2",
                    page_number=2,
                    content="Tuned PGVECTOR_HNSW index and Fastify edge proxy for 38ms p95 latency.",
                    token_count=14,
                    embedding=_unit_vec(0, secondary_idx=1, secondary_weight=0.35),
                ),
                # Tenant B chunk with exact same vector + keywords to test strict tenant isolation
                Chunk(
                    id=uuid.uuid4(),
                    candidate_id=cand_b_id,
                    document_id=doc_b_id,
                    source_type="resume",
                    section_label="Tenant B Secret Section",
                    page_number=1,
                    content="SECRET_TENANT_B PGVECTOR_HNSW Fastify confidential data.",
                    token_count=10,
                    embedding=_unit_vec(0),
                ),
            ]
        )
        await session.commit()

    return cand_a_id, slug_a, cand_b_id, slug_b, chunk_a1_id, chunk_a2_id


async def _cleanup_tenants(cand_ids: list[uuid.UUID]) -> None:
    redis = get_redis_client()
    for cid in cand_ids:
        async for key in redis.scan_iter(match=f"rag:{cid}:*"):
            await redis.delete(key)
        async for key in redis.scan_iter(match=f"jdfit:{cid}:*"):
            await redis.delete(key)
    async for key in redis.scan_iter(match="ratelimit:public_*"):
        await redis.delete(key)

    async with AsyncSessionLocal() as session:
        await session.execute(delete(Candidate).where(Candidate.id.in_(cand_ids)))
        await session.commit()


async def test_tenant_isolation_and_hybrid_rrf_advantage() -> None:
    """Retrieval must strictly isolate tenants and boost exact identifiers via BM25 + RRF."""
    cand_a_id, _, cand_b_id, _, _, chunk_a2_id = await _seed_two_tenants()
    fake_gemini = _FakeRAGGeminiService()

    try:
        async with AsyncSessionLocal() as session:
            results_a = await hybrid_retrieve(
                session=session,
                candidate_id=cand_a_id,
                query="PGVECTOR_HNSW Fastify",
                scope="all",
                top_k=8,
                gemini_service=fake_gemini,
            )

        assert len(results_a) == 2
        assert all("SECRET_TENANT_B" not in r.content for r in results_a)
        # Chunk A2 has both vector rank (#2) AND lexical rank (#1), beating A1 (#1 vector, no lexical)
        assert results_a[0].chunk_id == chunk_a2_id
        assert results_a[0].lexical_rank > 0.0
        assert results_a[0].rrf_score > results_a[1].rrf_score

        # Querying Tenant B must never leak Tenant A's chunks
        async with AsyncSessionLocal() as session:
            results_b = await hybrid_retrieve(
                session=session,
                candidate_id=cand_b_id,
                query="dense semantic search",
                scope="all",
                top_k=8,
                gemini_service=fake_gemini,
            )
        assert len(results_b) == 1
        assert "SECRET_TENANT_B" in results_b[0].content
    finally:
        await _cleanup_tenants([cand_a_id, cand_b_id])


async def test_chat_refusal_cache_invalidation_and_analytics() -> None:
    """Refusal logs chat_refusal; answered query caches in Redis and busts on index_version bump."""
    assert _filter_invalid_citations("Built X [C1, C2, C99].", {"C1", "C2"}) == "Built X [C1] [C2]."
    cand_a_id, slug_a, cand_b_id, slug_b, _, _ = await _seed_two_tenants()
    fake_gemini = _FakeRAGGeminiService()

    app.dependency_overrides[get_gemini_service] = lambda: fake_gemini
    app.dependency_overrides[get_s3_service] = lambda: _FakeS3Service()

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Unpublished tenant B returns 404
            unpub = await client.get(f"/api/public/u/{slug_b}")
            assert unpub.status_code == 404

            # Published tenant A returns presigned URL + starter prompts + logs profile_view
            pub = await client.get(f"/api/public/u/{slug_a}")
            assert pub.status_code == 200, pub.text
            pub_data = pub.json()
            assert len(pub_data["starter_prompts"]) >= 2
            assert "X-Amz-Expires=900" in pub_data["documents"][0]["download_url"]

            # 1. Refusal Test (unrelated query -> cosine < 0.38 and 0 lexical hits)
            refusal_resp = await client.post(
                f"/api/public/u/{slug_a}/chat",
                json={"query": "quantum cobol mainframe compiler", "scope": "all"},
            )
            assert refusal_resp.status_code == 200
            refusal_events = _parse_sse_events(refusal_resp.text)
            assert refusal_events[0] == ("citations", {})
            assert refusal_events[1][1]["delta"] == REFUSAL_MESSAGE
            assert refusal_events[-1][0] == "done"
            assert refusal_events[-1][1]["answered"] is False
            assert refusal_events[-1][1]["cache_hit"] is False
            assert fake_gemini.stream_call_count == 0

            # 2. First answered chat query -> cache miss + streams & strips invalid [C99]
            chat_1 = await client.post(
                f"/api/public/u/{slug_a}/chat",
                json={"query": "Tell me about PGVECTOR_HNSW", "scope": "all"},
            )
            assert chat_1.status_code == 200
            events_1 = _parse_sse_events(chat_1.text)
            assert events_1[0][0] == "citations"
            assert "C1" in events_1[0][1]
            token_text = "".join(d["delta"] for ev, d in events_1 if ev == "token")
            assert "[C1]" in token_text
            assert "[C99]" not in token_text
            assert events_1[-1][1]["cache_hit"] is False
            assert events_1[-1][1]["answered"] is True
            assert fake_gemini.stream_call_count == 1

            # 3. Identical query -> Redis cache hit (stream_call_count stays 1)
            chat_2 = await client.post(
                f"/api/public/u/{slug_a}/chat",
                json={"query": "  tell me about   pgvector_hnsw ", "scope": "all"},
            )
            events_2 = _parse_sse_events(chat_2.text)
            assert events_2[-1][1]["cache_hit"] is True
            assert fake_gemini.stream_call_count == 1

            # 4. Bump index_version -> forces fresh cache miss (stream_call_count becomes 2)
            async with AsyncSessionLocal() as session:
                await session.execute(
                    update(Candidate)
                    .where(Candidate.id == cand_a_id)
                    .values(index_version=Candidate.index_version + 1)
                )
                await session.commit()

            chat_3 = await client.post(
                f"/api/public/u/{slug_a}/chat",
                json={"query": "Tell me about PGVECTOR_HNSW", "scope": "all"},
            )
            events_3 = _parse_sse_events(chat_3.text)
            assert events_3[-1][1]["cache_hit"] is False
            assert fake_gemini.stream_call_count == 2

            # 5. Verify analytics_events & GET /api/candidate/analytics
            async with AsyncSessionLocal() as session:
                refusal_rows = (
                    await session.execute(
                        select(AnalyticsEvent).where(
                            AnalyticsEvent.candidate_id == cand_a_id,
                            AnalyticsEvent.event_type == "chat_refusal",
                        )
                    )
                ).scalars().all()
                assert len(refusal_rows) == 1

            jwt_a = create_access_jwt(str(cand_a_id), slug_a)
            analytics_resp = await client.get(
                "/api/candidate/analytics",
                headers={"Authorization": f"Bearer {jwt_a}"},
            )
            assert analytics_resp.status_code == 200, analytics_resp.text
            analytics = analytics_resp.json()
            assert analytics["profile_views"] == 1
            assert analytics["total_chat_queries"] == 4
            assert analytics["refusal_count"] == 1
            assert analytics["cache_hit_rate"] == 0.25
            assert analytics["p50_latency_ms"] is not None
            assert analytics["p95_latency_ms"] is not None
            assert analytics["unanswered_queries"][0]["query_text"] == "quantum cobol mainframe compiler"
    finally:
        app.dependency_overrides.clear()
        await _cleanup_tenants([cand_a_id, cand_b_id])


async def test_jd_fit_schema_grounding_and_rate_limiter() -> None:
    """JD Fit returns grounded citations + markdown_export; rate limiter returns HTTP 429."""
    cand_a_id, slug_a, cand_b_id, _, _, _ = await _seed_two_tenants()
    fake_gemini = _FakeRAGGeminiService()

    app.dependency_overrides[get_gemini_service] = lambda: fake_gemini

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            jd_payload = {
                "job_description": (
                    "We are hiring a Senior Distributed AI Engineer with deep expertise in "
                    "PostgreSQL pgvector indexing, Fastify API services, and Kubernetes operators."
                )
            }
            headers_ip = {"X-Forwarded-For": "203.0.113.42"}

            # 1. JD Fit Schema & Grounding Verification
            resp = await client.post(
                f"/api/public/u/{slug_a}/jd-fit",
                headers=headers_ip,
                json=jd_payload,
            )
            assert resp.status_code == 200, resp.text
            fit = JDFitResponse.model_validate(resp.json())
            assert fit.role_title == "Senior Distributed AI Engineer"
            assert fit.markdown_export.strip()
            assert len(fit.strong_evidence) == 1
            assert len(fit.strong_evidence[0].explanation.split()) <= 15
            # Hallucinated fake_cid must have been stripped by grounding validator
            assert len(fit.strong_evidence[0].citations) == 1
            assert fit.strong_evidence[0].citations[0].section_label.startswith("Hybrid Search Design")
            assert len(fit.missing_gaps) == 1
            assert len(fit.interview_questions) == 1
            assert fake_gemini.jd_synth_count == 1

            # 2. Rate Limiter & Cache Check: unchanged JD hits Redis cache (jd_synth_count stays 1)
            for _ in range(9):
                ok_resp = await client.post(
                    f"/api/public/u/{slug_a}/jd-fit",
                    headers=headers_ip,
                    json=jd_payload,
                )
                assert ok_resp.status_code == 200
            assert fake_gemini.jd_synth_count == 1

            limited = await client.post(
                f"/api/public/u/{slug_a}/jd-fit",
                headers=headers_ip,
                json=jd_payload,
            )
            assert limited.status_code == 429
            assert "Retry-After" in limited.headers
    finally:
        app.dependency_overrides.clear()
        await _cleanup_tenants([cand_a_id, cand_b_id])


async def test_holistic_experience_timeline_chunking_and_retrieval() -> None:
    """Experience timeline helper & holistic retrieval must capture all experience chunks cleanly."""
    from app.schemas.portfolio import CandidatePortfolioSchema, ExperienceItem
    from app.services.chunker import _parse_period_months, chunk_resume

    assert _parse_period_months("Jan 2022 – Nov 2022") == 11
    assert _parse_period_months("2020 - 2022") == 36

    profile = CandidatePortfolioSchema(
        full_name="Test Engineer",
        headline="Backend Engineer",
        summary="Distributed systems builder.",
        experience=[
            ExperienceItem(company="Acme Corp", role="Engineer", period="Jan 2022 – Nov 2022"),
            ExperienceItem(company="Beta Labs", role="Senior Engineer", period="Jan 2023 – Dec 2023"),
        ],
    )
    chunks = chunk_resume(profile)
    summary_chunk = next(c for c in chunks if c.section_label == "Resume: Summary & Skills")
    assert "Work Experience Timeline:" in summary_chunk.content
    assert "~23 months (~1.9 years)" in summary_chunk.content

    cand_a_id = uuid.uuid4()
    cand_b_id = uuid.uuid4()
    doc_a_id = uuid.uuid4()
    doc_b_id = uuid.uuid4()
    exp1_id = uuid.uuid4()
    exp2_id = uuid.uuid4()

    async with AsyncSessionLocal() as session:
        session.add_all(
            [
                Candidate(
                    id=cand_a_id,
                    github_id=f"gh-hol-a-{uuid.uuid4().hex[:8]}",
                    github_username=f"hol-a-{uuid.uuid4().hex[:6]}",
                    slug=f"hol-a-{uuid.uuid4().hex[:6]}",
                    is_published=True,
                ),
                Candidate(
                    id=cand_b_id,
                    github_id=f"gh-hol-b-{uuid.uuid4().hex[:8]}",
                    github_username=f"hol-b-{uuid.uuid4().hex[:6]}",
                    slug=f"hol-b-{uuid.uuid4().hex[:6]}",
                    is_published=False,
                ),
            ]
        )
        await session.flush()
        session.add_all(
            [
                Document(
                    id=doc_a_id,
                    candidate_id=cand_a_id,
                    source_type="resume",
                    title="Resume A",
                    status="indexed",
                ),
                Document(
                    id=doc_b_id,
                    candidate_id=cand_b_id,
                    source_type="resume",
                    title="Resume B",
                    status="indexed",
                ),
            ]
        )
        await session.flush()
        session.add_all(
            [
                Chunk(
                    id=exp1_id,
                    candidate_id=cand_a_id,
                    document_id=doc_a_id,
                    source_type="resume",
                    section_label="Resume: Experience - Acme Corp (Engineer)",
                    content="Company: Acme Corp\nRole: Engineer\nPeriod: Jan 2022 – Nov 2022",
                    token_count=15,
                    embedding=_unit_vec(0),
                    metadata_json={"entity_type": "experience"},
                ),
                Chunk(
                    id=exp2_id,
                    candidate_id=cand_a_id,
                    document_id=doc_a_id,
                    source_type="resume",
                    section_label="Resume: Experience - Beta Labs (Senior Engineer)",
                    content="Company: Beta Labs\nRole: Senior Engineer\nPeriod: Jan 2023 – Dec 2023",
                    token_count=15,
                    embedding=_unit_vec(5),
                    metadata_json={"entity_type": "experience"},
                ),
                Chunk(
                    id=uuid.uuid4(),
                    candidate_id=cand_b_id,
                    document_id=doc_b_id,
                    source_type="resume",
                    section_label="Resume: Experience - Secret Corp",
                    content="Company: Secret Corp\nRole: Principal\nPeriod: Jan 2018 – Dec 2025",
                    token_count=15,
                    embedding=_unit_vec(0),
                    metadata_json={"entity_type": "experience"},
                ),
            ]
        )
        await session.commit()

    fake_gemini = _FakeRAGGeminiService()
    try:
        async with AsyncSessionLocal() as session:
            # top_k=1 would miss exp2_id (orthogonal _unit_vec(5)), holistic lookup appends exp2_id for A only
            results = await hybrid_retrieve(
                session=session,
                candidate_id=cand_a_id,
                query="How many years of experience does the candidate have?",
                scope="all",
                top_k=1,
                gemini_service=fake_gemini,
                allow_holistic_expansion=True,
            )
        returned_ids = {c.chunk_id for c in results}
        assert exp1_id in returned_ids
        assert exp2_id in returned_ids
        assert all("Secret Corp" not in c.content for c in results)
    finally:
        await _cleanup_tenants([cand_a_id, cand_b_id])
