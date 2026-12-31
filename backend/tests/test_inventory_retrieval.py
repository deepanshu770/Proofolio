"""Unit tests for project/paper holistic expansion and verified portfolio inventory retrieval."""

import json
import types as py_types
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from typing import Any, Self

from app.domain.models import RetrievedChunk
from app.repositories.retrieval_repo import RetrievalRepository, build_websearch_or_query
from app.schemas.public import ChatScope
from app.services.chat import RagChatService
from app.services.retrieval import (
    HybridRetriever,
    build_portfolio_inventory_chunk,
)


def _make_row(
    *,
    chunk_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    source_type: str = "resume",
    section_label: str = "Resume: Project - Alpha",
    page_number: int | None = None,
    content: str = "Built Alpha with Python.",
    source_url: str | None = None,
    cosine_similarity: float = 0.72,
    lexical_rank: float = 0.0,
) -> dict[str, Any]:
    return {
        "chunk_id": chunk_id or uuid.uuid4(),
        "document_id": document_id or uuid.uuid4(),
        "source_type": source_type,
        "section_label": section_label,
        "page_number": page_number,
        "content": content,
        "source_url": source_url,
        "cosine_similarity": cosine_similarity,
        "lexical_rank": lexical_rank,
    }


class _FakeEmbedder:
    async def embed_texts(self, items: list[tuple[str, str]]) -> list[list[float]]:
        return [[0.1] * 768 for _ in items]

    async def embed_query(self, query: str) -> list[float]:
        return [0.1] * 768


class _FakeRetrievalRepo:
    def __init__(
        self,
        *,
        vec_rows: Sequence[Any] = (),
        lex_rows: Sequence[Any] = (),
        holistic_rows: Sequence[Any] = (),
        rep_rows: Sequence[Any] = (),
        profile_json: dict[str, Any] | None = None,
        indexed_docs: list[dict[str, Any]] | None = None,
    ) -> None:
        self._vec_rows = vec_rows
        self._lex_rows = lex_rows
        self._holistic_rows = holistic_rows
        self._rep_rows = rep_rows
        self._profile_json = profile_json or {}
        self._indexed_docs = indexed_docs or []
        self.holistic_called = False
        self.rep_called = False
        self.inventory_called = False

    async def fetch_hybrid_branches(
        self,
        *,
        candidate_id: uuid.UUID,
        query_vec_literal: str,
        cleaned_query: str,
        scope: ChatScope,
        branch_limit: int = 20,
    ) -> tuple[Sequence[Any], Sequence[Any]]:
        return self._vec_rows, self._lex_rows

    async def fetch_holistic_resume_rows(
        self,
        *,
        candidate_id: uuid.UUID,
        query_vec_literal: str,
        limit: int = 20,
    ) -> Sequence[Any]:
        self.holistic_called = True
        return list(self._holistic_rows)[:limit]

    async def fetch_candidate_inventory_data(
        self,
        *,
        candidate_id: uuid.UUID,
        scope: ChatScope,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        self.inventory_called = True
        profile = self._profile_json if scope in ("all", "resume_insights") else {}
        return profile, list(self._indexed_docs)

    async def fetch_per_document_representative_rows(
        self,
        *,
        candidate_id: uuid.UUID,
        query_vec_literal: str,
        scope: ChatScope,
        max_docs: int = 15,
    ) -> Sequence[Any]:
        self.rep_called = True
        return list(self._rep_rows)[:max_docs]


def test_build_portfolio_inventory_chunk_respects_scopes() -> None:
    """Inventory chunk isolates data by scope and returns None when empty."""
    cid = uuid.uuid4()
    profile = {
        "projects": [
            {
                "name": "VectorPulse",
                "tagline": "Hybrid search engine",
                "technologies": ["Python", "pgvector"],
                "repo_url": "https://github.com/u/vectorpulse",
            }
        ],
        "publications_or_achievements": [
            "Published: Adaptive RRF in IEEE 2025",
            "Winner: Systems Hackathon 2021",
        ],
    }
    docs = [
        {
            "id": uuid.uuid4(),
            "source_type": "github_markdown",
            "title": "u/vectorpulse",
            "github_repo": "u/vectorpulse",
            "source_url": "https://github.com/u/vectorpulse",
            "linked_project_name": None,
        },
        {
            "id": uuid.uuid4(),
            "source_type": "research_paper",
            "title": "Adaptive RRF Paper",
            "github_repo": None,
            "source_url": None,
            "linked_project_name": "VectorPulse",
        },
        {
            "id": uuid.uuid4(),
            "source_type": "project_report",
            "title": "Benchmark Report",
            "github_repo": None,
            "source_url": None,
            "linked_project_name": None,
        },
    ]

    all_chunk = build_portfolio_inventory_chunk(
        candidate_id=cid, scope="all", profile_json=profile, indexed_docs=docs
    )
    assert all_chunk is not None
    assert all_chunk.source_type == "portfolio_inventory"
    assert "Resume Projects (1):" in all_chunk.content
    assert "Indexed GitHub Repositories (1):" in all_chunk.content
    assert "Indexed Research Paper PDFs (1):" in all_chunk.content
    assert "Indexed Project Report PDFs (1):" in all_chunk.content

    gh_chunk = build_portfolio_inventory_chunk(
        candidate_id=cid, scope="github", profile_json=profile, indexed_docs=docs
    )
    assert gh_chunk is not None
    assert "Indexed GitHub Repositories (1):" in gh_chunk.content
    assert "Resume Projects" not in gh_chunk.content
    assert "Indexed Research Paper PDFs" not in gh_chunk.content

    papers_chunk = build_portfolio_inventory_chunk(
        candidate_id=cid, scope="papers", profile_json=profile, indexed_docs=docs
    )
    assert papers_chunk is not None
    assert "Indexed Research Paper PDFs (1):" in papers_chunk.content
    assert "Resume Projects" not in papers_chunk.content
    assert "Indexed GitHub Repositories" not in papers_chunk.content

    resume_chunk = build_portfolio_inventory_chunk(
        candidate_id=cid, scope="resume_insights", profile_json=profile, indexed_docs=docs
    )
    assert resume_chunk is not None
    assert "Resume Projects (1):" in resume_chunk.content
    assert "Resume Publications & Achievements (2 entries" in resume_chunk.content
    assert "Indexed GitHub Repositories" not in resume_chunk.content

    empty_chunk = build_portfolio_inventory_chunk(
        candidate_id=cid, scope="all", profile_json={}, indexed_docs=[]
    )
    assert empty_chunk is None


async def test_hybrid_retriever_expands_projects_and_appends_inventory() -> None:
    """Project-count queries expand holistic project rows, per-repo chunks, and inventory."""
    cid = uuid.uuid4()
    vec_rows = [_make_row(section_label="Resume: Project - P1", content="Built P1 in Python")]
    holistic_rows = [
        vec_rows[0],
        _make_row(section_label="Resume: Project - P2", content="Built P2 in Python"),
        _make_row(section_label="Resume: Project - P3", content="Built P3 in Go"),
    ]
    rep_rows = [
        _make_row(
            source_type="github_markdown",
            section_label="GitHub: u/repo-a/README.md > Overview",
            content="Repo A uses Python and FastAPI.",
        ),
        _make_row(
            source_type="github_markdown",
            section_label="GitHub: u/repo-b/README.md > Overview",
            content="Repo B uses Python and pgvector.",
        ),
    ]
    profile = {
        "projects": [
            {"name": "P1", "tagline": "One", "technologies": ["Python"]},
            {"name": "P2", "tagline": "Two", "technologies": ["Python"]},
            {"name": "P3", "tagline": "Three", "technologies": ["Go"]},
        ]
    }
    docs = [
        {"id": uuid.uuid4(), "source_type": "github_markdown", "title": "u/repo-a", "github_repo": "u/repo-a"},
        {"id": uuid.uuid4(), "source_type": "github_markdown", "title": "u/repo-b", "github_repo": "u/repo-b"},
    ]
    repo = _FakeRetrievalRepo(
        vec_rows=vec_rows,
        holistic_rows=holistic_rows,
        rep_rows=rep_rows,
        profile_json=profile,
        indexed_docs=docs,
    )
    retriever = HybridRetriever(repository=repo, embedder=_FakeEmbedder())  # type: ignore[arg-type]

    chunks = await retriever.retrieve(
        cid,
        "How many projects did he do in Python?",
        scope="all",
        top_k=1,
        allow_holistic_expansion=True,
    )

    assert repo.holistic_called is True
    assert repo.rep_called is True
    assert repo.inventory_called is True
    labels = [c.section_label for c in chunks]
    assert "Resume: Project - P2" in labels
    assert "Resume: Project - P3" in labels
    assert "GitHub: u/repo-a/README.md > Overview" in labels
    assert "GitHub: u/repo-b/README.md > Overview" in labels
    assert labels[-1] == "Portfolio Inventory (Verified Index)"
    assert chunks[-1].source_type == "portfolio_inventory"


async def test_paper_count_fallback_rescues_papers_and_keeps_unanswerable_refusals() -> None:
    """Empty semantic retrieval rescues valid paper-count queries but keeps out-of-domain refusals."""
    cid = uuid.uuid4()
    low_vec = [_make_row(cosine_similarity=0.22, content="Equation 4 loss derivation.")]

    # 1. Candidate HAS indexed research papers -> paper-count fallback succeeds
    paper_rep = [
        _make_row(
            source_type="research_paper",
            section_label="Paper A, p.1",
            page_number=1,
            content="Published at NeurIPS 2024.",
            cosine_similarity=0.25,
        ),
        _make_row(
            source_type="research_paper",
            section_label="Paper B, p.1",
            page_number=1,
            content="Preprint arXiv 2025.",
            cosine_similarity=0.24,
        ),
    ]
    repo_with_papers = _FakeRetrievalRepo(
        vec_rows=low_vec,
        rep_rows=paper_rep,
        indexed_docs=[
            {"id": uuid.uuid4(), "source_type": "research_paper", "title": "Paper A"},
            {"id": uuid.uuid4(), "source_type": "research_paper", "title": "Paper B"},
        ],
    )
    retriever_papers = HybridRetriever(
        repository=repo_with_papers, embedder=_FakeEmbedder()  # type: ignore[arg-type]
    )
    res_papers = await retriever_papers.retrieve(
        cid,
        "How many research papers are published?",
        scope="papers",
        top_k=5,
        allow_holistic_expansion=True,
    )
    assert len(res_papers) == 3
    assert res_papers[-1].source_type == "portfolio_inventory"
    assert "Indexed Research Paper PDFs (2):" in res_papers[-1].content

    # 2. Candidate has NO papers and NO publications -> refuses cleanly
    repo_no_papers = _FakeRetrievalRepo(
        vec_rows=low_vec,
        profile_json={"projects": [{"name": "P1", "tagline": "App"}]},
        indexed_docs=[{"id": uuid.uuid4(), "source_type": "github_markdown", "title": "u/p1"}],
    )
    retriever_no_papers = HybridRetriever(
        repository=repo_no_papers, embedder=_FakeEmbedder()  # type: ignore[arg-type]
    )
    reasons_no_papers: list[str] = []
    assert (
        await retriever_no_papers.retrieve(
            cid,
            "How many research papers are published?",
            scope="all",
            top_k=5,
            refusal_reason_out=reasons_no_papers,
            allow_holistic_expansion=True,
        )
        == []
    )
    assert reasons_no_papers == ["below_threshold"]

    # 3. Unanswerable non-artifact queries (U01 COBOL, U05 HIPAA) still refuse cleanly
    for bad_q in (
        "How many years of production COBOL mainframe experience does Aarav have?",
        "Has Aarav published clinical HIPAA medical imaging trials?",
    ):
        assert (
            await retriever_papers.retrieve(
                cid,
                bad_q,
                scope="all",
                top_k=5,
                allow_holistic_expansion=True,
            )
            == []
        )


async def test_rag_chat_service_preserves_long_inventory_chunk_and_cites_it() -> None:
    """RagChatService must not truncate portfolio_inventory at 1300 chars and emits valid citations."""
    cid = uuid.uuid4()
    long_inventory = "\n".join(
        [f"- Project_{i}: Distributed service #{i} | Technologies: Python, pgvector" for i in range(40)]
    )
    assert len(long_inventory) > 2000

    inventory_chunk = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        source_type="portfolio_inventory",
        section_label="Portfolio Inventory (Verified Index)",
        page_number=None,
        content=long_inventory,
        source_url=None,
        cosine_similarity=1.0,
        lexical_rank=0.0,
        rrf_score=0.0,
    )

    seen_prompts: list[str] = []

    class _FakeStreamer:
        async def stream_grounded_chat(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
            seen_prompts.append(user_prompt)
            yield "The candidate completed 40 Python projects [C1]."

    class _FakeCache:
        async def get_json(self, key: str) -> Any | None:
            return None

        async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
            return None

    class _FakeAnalytics:
        async def record(self, **kwargs: Any) -> None:
            return None

    @asynccontextmanager
    async def _fake_session_factory() -> AsyncIterator[Any]:
        yield object()

    async def _fake_retrieve(**kwargs: Any) -> list[RetrievedChunk]:
        return [inventory_chunk]

    tracer = py_types.SimpleNamespace(
        trace_request=lambda *a, **kw: _NullCtx(),
    )

    service = RagChatService(
        streamer=_FakeStreamer(),  # type: ignore[arg-type]
        cache=_FakeCache(),
        analytics=_FakeAnalytics(),  # type: ignore[arg-type]
        tracer=tracer,  # type: ignore[arg-type]
        session_factory=_fake_session_factory,
        retrieve_fn=_fake_retrieve,
    )

    frames = [
        frame
        async for frame in service.stream_events(
            candidate_id=cid,
            index_version=1,
            query="How many projects did he do in Python?",
            scope="all",
            log_analytics=False,
        )
    ]

    assert len(seen_prompts) == 1
    assert "Project_39" in seen_prompts[0]
    citation_event = next(f for f in frames if f.startswith("event: citations"))
    payload = json.loads(citation_event.split("data: ", 1)[1])
    assert payload["C1"]["source_type"] == "portfolio_inventory"
    assert any('"answered": true' in f for f in frames)


class _NullCtx:
    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def update(self, **kwargs: Any) -> None:
        return None


def test_retrieval_repo_uses_websearch_to_tsquery_and_or_formatting() -> None:
    """Lexical retrieval uses `websearch_to_tsquery` and OR-joins natural-language terms."""
    import inspect

    src = inspect.getsource(RetrievalRepository.fetch_hybrid_branches)
    assert "websearch_to_tsquery('english', :lexical_query)" in src
    assert "plainto_tsquery" not in src
    assert hasattr(RetrievalRepository, "fetch_candidate_inventory_data")
    assert hasattr(RetrievalRepository, "fetch_per_document_representative_rows")

    assert build_websearch_or_query("What AWS services does PrimeDeal use?") == (
        "AWS OR services OR PrimeDeal OR use"
    )
    assert build_websearch_or_query("Tell me about PGVECTOR_HNSW") == "PGVECTOR_HNSW"
    assert (
        build_websearch_or_query('"Kestrel Data Labs" -intern')
        == '"Kestrel Data Labs" -intern'
    )


async def test_fetch_hybrid_branches_passes_or_formatted_lexical_query() -> None:
    """`fetch_hybrid_branches` executes vector and `websearch_to_tsquery` SQL with OR-joined terms."""
    executed: list[tuple[str, dict[str, Any]]] = []

    class _FakeResult:
        def mappings(self) -> Self:
            return self

        def all(self) -> list[dict[str, Any]]:
            return []

    class _FakeSession:
        async def execute(self, stmt: Any, params: dict[str, Any]) -> _FakeResult:
            executed.append((str(stmt), params))
            return _FakeResult()

    repo = RetrievalRepository(_FakeSession())  # type: ignore[arg-type]
    await repo.fetch_hybrid_branches(
        candidate_id=uuid.uuid4(),
        query_vec_literal="[0.1,0.2]",
        cleaned_query="Which company did Aarav work at in Pune?",
        scope="all",
        branch_limit=20,
    )

    assert len(executed) == 2
    lex_sql, lex_params = executed[1]
    assert "websearch_to_tsquery('english', :lexical_query)" in lex_sql
    assert lex_params["lexical_query"] == "company OR Aarav OR work OR at OR in OR Pune"
