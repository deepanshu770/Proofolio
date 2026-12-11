"""Tenant-isolated Hybrid RAG retriever combining pgvector cosine search and PostgreSQL FTS."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tracing import get_tracer
from app.schemas.public import ChatScope
from app.services.gemini import GeminiService

MIN_COSINE_RELEVANCE = 0.38
RRF_K = 60
VECTOR_WEIGHT = 0.65
LEXICAL_WEIGHT = 0.35
BRANCH_LIMIT = 20

SCOPE_TO_SOURCE_TYPES: dict[ChatScope, list[str] | None] = {
    "all": None,
    "resume_insights": ["resume", "career_insight"],
    "github": ["github_markdown"],
    "papers": ["research_paper", "project_report", "architecture_doc"],
}

_HOLISTIC_QUERY_RE = re.compile(
    r"\b(?:years?|experience|work\s+history|career|timeline|background|overview|"
    r"summary|education|degree|companies|roles?|worked|projects?|how\s+many|total)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RetrievedChunk:
    """Single candidate evidence chunk ranked via Hybrid RAG RRF fusion."""

    chunk_id: UUID
    document_id: UUID
    source_type: str
    section_label: str
    page_number: int | None
    content: str
    source_url: str | None
    cosine_similarity: float
    lexical_rank: float
    rrf_score: float


def _format_pgvector(values: list[float]) -> str:
    """Serialize a float embedding list into pgvector text literal syntax."""
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"


def _row_to_chunk(row: Any, *, lexical_rank: float = 0.0, rrf_score: float = 0.0) -> RetrievedChunk:
    """Convert a SQLAlchemy row mapping into a `RetrievedChunk` dataclass."""
    return RetrievedChunk(
        chunk_id=row["chunk_id"],
        document_id=row["document_id"],
        source_type=row["source_type"],
        section_label=row["section_label"],
        page_number=row["page_number"],
        content=row["content"],
        source_url=row["source_url"],
        cosine_similarity=float(row["cosine_similarity"]),
        lexical_rank=lexical_rank,
        rrf_score=rrf_score,
    )


async def _fetch_retrieval_branches(
    session: AsyncSession,
    candidate_id: UUID,
    query_vec_literal: str,
    cleaned_query: str,
    scope: ChatScope,
) -> tuple[Sequence[Any], Sequence[Any]]:
    """Run vector cosine and full-text lexical SQL queries filtered by `candidate_id` and `scope`."""
    source_types = SCOPE_TO_SOURCE_TYPES[scope]
    scope_clause = "AND c.source_type = ANY(:source_types)" if source_types else ""
    params: dict[str, Any] = {
        "candidate_id": candidate_id,
        "query_vec": query_vec_literal,
        "query_text": cleaned_query,
        "branch_limit": BRANCH_LIMIT,
    }
    if source_types:
        params["source_types"] = source_types

    vector_sql = text(
        f"""
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.source_type,
            c.section_label,
            c.page_number,
            c.content,
            d.source_url,
            (1.0 - (c.embedding <=> CAST(:query_vec AS vector))) AS cosine_similarity
        FROM chunks c
        JOIN documents d
          ON d.id = c.document_id
         AND d.candidate_id = c.candidate_id
        WHERE c.candidate_id = :candidate_id
          {scope_clause}
        ORDER BY c.embedding <=> CAST(:query_vec AS vector) ASC
        LIMIT :branch_limit
        """
    )

    lexical_sql = text(
        f"""
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.source_type,
            c.section_label,
            c.page_number,
            c.content,
            d.source_url,
            (1.0 - (c.embedding <=> CAST(:query_vec AS vector))) AS cosine_similarity,
            ts_rank_cd(c.search_tsv, plainto_tsquery('english', :query_text)) AS lexical_rank
        FROM chunks c
        JOIN documents d
          ON d.id = c.document_id
         AND d.candidate_id = c.candidate_id
        WHERE c.candidate_id = :candidate_id
          {scope_clause}
          AND c.search_tsv @@ plainto_tsquery('english', :query_text)
        ORDER BY lexical_rank DESC
        LIMIT :branch_limit
        """
    )

    vec_rows = (await session.execute(vector_sql, params)).mappings().all()
    lex_rows = (await session.execute(lexical_sql, params)).mappings().all()
    return vec_rows, lex_rows


def _fuse_and_prune_rrf(
    vec_rows: Sequence[Any],
    lex_rows: Sequence[Any],
    top_k: int,
) -> list[RetrievedChunk]:
    """Combine vector and lexical ranks via weighted RRF and prune low-relevance tail chunks."""
    vec_ranks: dict[UUID, int] = {}
    lex_ranks: dict[UUID, int] = {}
    lex_scores: dict[UUID, float] = {}
    row_by_id: dict[UUID, Any] = {}

    for rank, row in enumerate(vec_rows, start=1):
        cid = row["chunk_id"]
        vec_ranks[cid] = rank
        row_by_id[cid] = row

    for rank, row in enumerate(lex_rows, start=1):
        cid = row["chunk_id"]
        lex_ranks[cid] = rank
        lex_scores[cid] = float(row["lexical_rank"])
        if cid not in row_by_id:
            row_by_id[cid] = row

    fused: list[RetrievedChunk] = []
    for cid, row in row_by_id.items():
        v_rank = vec_ranks.get(cid)
        l_rank = lex_ranks.get(cid)
        v_rrf = (1.0 / (RRF_K + v_rank)) if v_rank is not None else 0.0
        l_rrf = (1.0 / (RRF_K + l_rank)) if l_rank is not None else 0.0
        rrf_score = VECTOR_WEIGHT * v_rrf + LEXICAL_WEIGHT * l_rrf
        fused.append(
            _row_to_chunk(row, lexical_rank=lex_scores.get(cid, 0.0), rrf_score=rrf_score)
        )

    fused.sort(key=lambda item: item.rrf_score, reverse=True)
    eligible = [
        item
        for item in fused
        if item.cosine_similarity >= MIN_COSINE_RELEVANCE or item.lexical_rank > 0.0
    ]
    if not eligible:
        return []

    top_rrf = eligible[0].rrf_score
    top_cos = max(item.cosine_similarity for item in eligible)
    pruned = [eligible[0]]
    for item in eligible[1:]:
        if (
            item.lexical_rank > 0.0
            or item.rrf_score >= top_rrf * 0.60
            or item.cosine_similarity >= top_cos - 0.08
        ):
            pruned.append(item)

    return pruned[:top_k]


async def _expand_holistic_resume_chunks(
    session: AsyncSession,
    candidate_id: UUID,
    query_vec_literal: str,
    selected: list[RetrievedChunk],
    top_k: int,
) -> list[RetrievedChunk]:
    """Augment holistic career/timeline queries with structured resume entity chunks."""
    seen_ids = {c.chunk_id for c in selected}
    holistic_sql = text(
        """
        SELECT
            c.id AS chunk_id,
            c.document_id,
            c.source_type,
            c.section_label,
            c.page_number,
            c.content,
            d.source_url,
            (1.0 - (c.embedding <=> CAST(:query_vec AS vector))) AS cosine_similarity
        FROM chunks c
        JOIN documents d
          ON d.id = c.document_id
         AND d.candidate_id = c.candidate_id
        WHERE c.candidate_id = :candidate_id
          AND c.source_type = 'resume'
          AND c.metadata_json->>'entity_type' IN ('experience', 'summary_skills', 'education')
        LIMIT 8
        """
    )
    extra_rows = (
        await session.execute(
            holistic_sql,
            {"candidate_id": candidate_id, "query_vec": query_vec_literal},
        )
    ).mappings().all()

    expanded = list(selected)
    cap = max(top_k, 8)
    for row in extra_rows:
        if len(expanded) >= cap:
            break
        cid = row["chunk_id"]
        if cid in seen_ids:
            continue
        seen_ids.add(cid)
        expanded.append(_row_to_chunk(row))

    # Drop redundant "(Additional)" fallback page chunks once structured timeline/summary exist
    if any(
        c.section_label.startswith(("Resume: Experience", "Resume: Summary"))
        for c in expanded
    ):
        expanded = [
            c
            for c in expanded
            if not (c.source_type == "resume" and c.section_label.endswith("(Additional)"))
        ]
    return expanded


def _record_retrieval_refusal(
    ret_obs: Any,
    refusal_reason_out: list[str] | None,
    reason: str,
    *,
    max_cosine: float = 0.0,
) -> list[RetrievedChunk]:
    """Record refusal reason and trace metadata for empty/low-relevance retrieval."""
    if refusal_reason_out is not None:
        refusal_reason_out.append(reason)
    ret_obs.update(
        output=[],
        metadata={"max_cosine": round(max_cosine, 4), "refusal_reason": reason},
    )
    return []


def _record_retrieval_success(
    ret_obs: Any,
    selected: list[RetrievedChunk],
    *,
    vec_count: int,
    lex_count: int,
    max_cosine: float,
) -> None:
    """Record ranked chunk trace summary."""
    ret_obs.update(
        output=[
            {
                "chunk_id": str(c.chunk_id),
                "source_type": c.source_type,
                "section_label": c.section_label,
                "cosine_similarity": round(c.cosine_similarity, 4),
                "rrf_score": round(c.rrf_score, 5),
            }
            for c in selected
        ],
        metadata={
            "vector_candidates": vec_count,
            "lexical_candidates": lex_count,
            "returned_chunks": len(selected),
            "max_cosine": round(max_cosine, 4),
        },
    )


async def hybrid_retrieve(
    session: AsyncSession,
    candidate_id: UUID,
    query: str,
    scope: ChatScope = "all",
    top_k: int = 8,
    gemini_service: GeminiService | None = None,
    refusal_reason_out: list[str] | None = None,
    allow_holistic_expansion: bool = False,
) -> list[RetrievedChunk]:
    """Run tenant-isolated pgvector + PostgreSQL tsvector retrieval with weighted RRF."""
    cleaned_query = query.strip()

    with get_tracer().observe(
        "retriever",
        "retrieve-hybrid-context",
        input_data={"query": cleaned_query[:1000], "scope": scope, "top_k": top_k},
        metadata={"candidate_id": str(candidate_id)},
    ) as ret_obs:
        if not cleaned_query:
            return _record_retrieval_refusal(ret_obs, refusal_reason_out, "no_chunks")

        gemini = gemini_service or GeminiService()
        query_vec_literal = _format_pgvector(await gemini.embed_query(cleaned_query))

        vec_rows, lex_rows = await _fetch_retrieval_branches(
            session, candidate_id, query_vec_literal, cleaned_query, scope
        )
        max_cosine = max((float(row["cosine_similarity"]) for row in vec_rows), default=0.0)

        if not vec_rows and not lex_rows:
            return _record_retrieval_refusal(ret_obs, refusal_reason_out, "no_chunks")

        if max_cosine < MIN_COSINE_RELEVANCE and not lex_rows:
            return _record_retrieval_refusal(
                ret_obs, refusal_reason_out, "below_threshold", max_cosine=max_cosine
            )

        selected = _fuse_and_prune_rrf(vec_rows, lex_rows, top_k)
        if not selected:
            return _record_retrieval_refusal(
                ret_obs, refusal_reason_out, "below_threshold", max_cosine=max_cosine
            )

        if (
            allow_holistic_expansion
            and scope in ("all", "resume_insights")
            and _HOLISTIC_QUERY_RE.search(cleaned_query)
        ):
            selected = await _expand_holistic_resume_chunks(
                session, candidate_id, query_vec_literal, selected, top_k
            )

        _record_retrieval_success(
            ret_obs,
            selected,
            vec_count=len(vec_rows),
            lex_count=len(lex_rows),
            max_cosine=max_cosine,
        )
        return selected
