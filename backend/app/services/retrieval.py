from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
    return "[" + ",".join(f"{v:.8f}" for v in values) + "]"


async def hybrid_retrieve(
    session: AsyncSession,
    candidate_id: UUID,
    query: str,
    scope: ChatScope = "all",
    top_k: int = 8,
    gemini_service: GeminiService | None = None,
) -> list[RetrievedChunk]:
    """Run tenant-isolated pgvector + PostgreSQL tsvector retrieval with weighted RRF."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return []

    gemini = gemini_service or GeminiService()
    query_vec_list = await gemini.embed_query(cleaned_query)
    query_vec_literal = _format_pgvector(query_vec_list)
    source_types = SCOPE_TO_SOURCE_TYPES[scope]

    scope_clause = "AND c.source_type = ANY(:source_types)" if source_types else ""
    params: dict = {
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

    if not vec_rows and not lex_rows:
        return []

    max_cosine = max((float(row["cosine_similarity"]) for row in vec_rows), default=0.0)
    if max_cosine < MIN_COSINE_RELEVANCE and len(lex_rows) == 0:
        return []

    vec_ranks: dict[UUID, int] = {}
    lex_ranks: dict[UUID, int] = {}
    lex_scores: dict[UUID, float] = {}
    row_by_id: dict[UUID, dict] = {}

    for rank, row in enumerate(vec_rows, start=1):
        cid = row["chunk_id"]
        vec_ranks[cid] = rank
        row_by_id[cid] = dict(row)

    for rank, row in enumerate(lex_rows, start=1):
        cid = row["chunk_id"]
        lex_ranks[cid] = rank
        lex_scores[cid] = float(row["lexical_rank"])
        if cid not in row_by_id:
            row_by_id[cid] = dict(row)

    fused: list[RetrievedChunk] = []
    for cid, row in row_by_id.items():
        v_rank = vec_ranks.get(cid)
        l_rank = lex_ranks.get(cid)
        v_rrf = (1.0 / (RRF_K + v_rank)) if v_rank is not None else 0.0
        l_rrf = (1.0 / (RRF_K + l_rank)) if l_rank is not None else 0.0
        rrf_score = VECTOR_WEIGHT * v_rrf + LEXICAL_WEIGHT * l_rrf

        fused.append(
            RetrievedChunk(
                chunk_id=cid,
                document_id=row["document_id"],
                source_type=row["source_type"],
                section_label=row["section_label"],
                page_number=row["page_number"],
                content=row["content"],
                source_url=row["source_url"],
                cosine_similarity=float(row["cosine_similarity"]),
                lexical_rank=lex_scores.get(cid, 0.0),
                rrf_score=rrf_score,
            )
        )

    fused.sort(key=lambda item: item.rrf_score, reverse=True)
    eligible = [
        item for item in fused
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
