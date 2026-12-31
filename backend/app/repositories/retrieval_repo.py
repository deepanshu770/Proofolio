"""Repository for tenant-isolated pgvector cosine and PostgreSQL FTS retrieval queries."""

import re
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.public import ChatScope

SCOPE_TO_SOURCE_TYPES: dict[ChatScope, list[str] | None] = {
    "all": None,
    "resume_insights": ["resume", "career_insight"],
    "github": ["github_markdown"],
    "papers": ["research_paper", "project_report", "architecture_doc"],
}

_ARTIFACT_DOC_SOURCE_TYPES: tuple[str, ...] = (
    "github_markdown",
    "research_paper",
    "project_report",
    "architecture_doc",
)

_EXPLICIT_WEBSEARCH_RE = re.compile(r'"|\bOR\b|(?:^|\s)-\w')
_QUERY_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_+#.-]*")
_QUESTION_FILLER_WORDS = frozenset(
    {
        "what",
        "which",
        "who",
        "whom",
        "whose",
        "where",
        "when",
        "why",
        "how",
        "does",
        "did",
        "do",
        "has",
        "have",
        "had",
        "can",
        "could",
        "would",
        "should",
        "will",
        "shall",
        "may",
        "might",
        "must",
        "is",
        "are",
        "was",
        "were",
        "am",
        "be",
        "been",
        "being",
        "tell",
        "show",
        "list",
        "give",
        "explain",
        "describe",
        "mention",
        "about",
        "me",
        "please",
        "any",
        "many",
        "much",
        "some",
    }
)


def build_websearch_or_query(cleaned_query: str) -> str:
    """Format natural-language queries with `OR` for `websearch_to_tsquery` while preserving explicit syntax."""
    stripped = cleaned_query.strip()
    if not stripped or _EXPLICIT_WEBSEARCH_RE.search(stripped):
        return stripped

    raw_tokens = [tok.rstrip(".,;:!?") for tok in _QUERY_TOKEN_RE.findall(stripped)]
    tokens = [tok for tok in raw_tokens if tok]
    if not tokens:
        return stripped

    meaningful = [tok for tok in tokens if tok.lower() not in _QUESTION_FILLER_WORDS]
    chosen = meaningful or tokens

    deduped: list[str] = []
    seen: set[str] = set()
    for tok in chosen:
        lowered = tok.lower()
        if lowered not in seen:
            seen.add(lowered)
            deduped.append(tok)

    return " OR ".join(deduped)

_CHUNK_PROJECTION = """
    c.id AS chunk_id,
    c.document_id,
    c.source_type,
    c.section_label,
    c.page_number,
    c.content,
    d.source_url,
    (1.0 - (c.embedding <=> CAST(:query_vec AS vector))) AS cosine_similarity
"""


class RetrievalRepository:
    """Encapsulates tenant-isolated pgvector semantic and tsvector lexical SQL queries."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind an active `AsyncSession`."""
        self._session = session

    async def fetch_hybrid_branches(
        self,
        *,
        candidate_id: UUID,
        query_vec_literal: str,
        cleaned_query: str,
        scope: ChatScope,
        branch_limit: int = 20,
    ) -> tuple[Sequence[Any], Sequence[Any]]:
        """Run vector cosine and full-text lexical SQL queries filtered by `candidate_id` and `scope`."""
        source_types = SCOPE_TO_SOURCE_TYPES[scope]
        scope_clause = "AND c.source_type = ANY(:source_types)" if source_types else ""
        lexical_query = build_websearch_or_query(cleaned_query)
        params: dict[str, Any] = {
            "candidate_id": candidate_id,
            "query_vec": query_vec_literal,
            "lexical_query": lexical_query,
            "branch_limit": branch_limit,
        }
        if source_types:
            params["source_types"] = source_types

        vector_sql = text(
            f"""
            SELECT {_CHUNK_PROJECTION}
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
            SELECT {_CHUNK_PROJECTION},
                ts_rank_cd(c.search_tsv, websearch_to_tsquery('english', :lexical_query)) AS lexical_rank
            FROM chunks c
            JOIN documents d
              ON d.id = c.document_id
             AND d.candidate_id = c.candidate_id
            WHERE c.candidate_id = :candidate_id
              {scope_clause}
              AND c.search_tsv @@ websearch_to_tsquery('english', :lexical_query)
            ORDER BY lexical_rank DESC
            LIMIT :branch_limit
            """
        )

        vec_rows = (await self._session.execute(vector_sql, params)).mappings().all()
        lex_rows = (await self._session.execute(lexical_sql, params)).mappings().all()
        return vec_rows, lex_rows

    async def fetch_holistic_resume_rows(
        self,
        *,
        candidate_id: UUID,
        query_vec_literal: str,
        limit: int = 20,
    ) -> Sequence[Any]:
        """Fetch structured resume entity chunks (`experience`, `project`, `summary_skills`, `education`)."""
        holistic_sql = text(
            f"""
            SELECT {_CHUNK_PROJECTION}
            FROM chunks c
            JOIN documents d
              ON d.id = c.document_id
             AND d.candidate_id = c.candidate_id
            WHERE c.candidate_id = :candidate_id
              AND c.source_type = 'resume'
              AND c.metadata_json->>'entity_type' IN ('experience', 'project', 'summary_skills', 'education')
            LIMIT :row_limit
            """
        )
        return (
            (
                await self._session.execute(
                    holistic_sql,
                    {
                        "candidate_id": candidate_id,
                        "query_vec": query_vec_literal,
                        "row_limit": limit,
                    },
                )
            )
            .mappings()
            .all()
        )

    async def fetch_candidate_inventory_data(
        self,
        *,
        candidate_id: UUID,
        scope: ChatScope,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """Fetch scoped `profile_json` and indexed document metadata for inventory queries."""
        profile_json: dict[str, Any] = {}
        if scope in ("all", "resume_insights"):
            profile_sql = text(
                """
                SELECT profile_json
                FROM candidates
                WHERE id = :candidate_id
                """
            )
            profile_row = (
                await self._session.execute(profile_sql, {"candidate_id": candidate_id})
            ).mappings().first()
            if profile_row and isinstance(profile_row["profile_json"], dict):
                profile_json = profile_row["profile_json"]

        source_types = SCOPE_TO_SOURCE_TYPES[scope]
        scope_clause = "AND source_type = ANY(:source_types)" if source_types else ""
        params: dict[str, Any] = {"candidate_id": candidate_id}
        if source_types:
            params["source_types"] = source_types

        docs_sql = text(
            f"""
            SELECT id, source_type, title, linked_project_name, github_repo, source_url
            FROM documents
            WHERE candidate_id = :candidate_id
              AND status = 'indexed'
              {scope_clause}
            ORDER BY created_at ASC
            """
        )
        doc_rows = (await self._session.execute(docs_sql, params)).mappings().all()
        return profile_json, [dict(row) for row in doc_rows]

    async def fetch_per_document_representative_rows(
        self,
        *,
        candidate_id: UUID,
        query_vec_literal: str,
        scope: ChatScope,
        max_docs: int = 15,
    ) -> Sequence[Any]:
        """Fetch the top-matching chunk per indexed GitHub or PDF document within `scope`."""
        allowed = SCOPE_TO_SOURCE_TYPES[scope]
        if allowed is None:
            target_source_types = list(_ARTIFACT_DOC_SOURCE_TYPES)
        else:
            target_source_types = [st for st in allowed if st in _ARTIFACT_DOC_SOURCE_TYPES]

        if not target_source_types:
            return []

        rep_sql = text(
            f"""
            SELECT *
            FROM (
                SELECT DISTINCT ON (c.document_id)
                    {_CHUNK_PROJECTION}
                FROM chunks c
                JOIN documents d
                  ON d.id = c.document_id
                 AND d.candidate_id = c.candidate_id
                WHERE c.candidate_id = :candidate_id
                  AND d.status = 'indexed'
                  AND c.source_type = ANY(:target_source_types)
                ORDER BY c.document_id, (c.embedding <=> CAST(:query_vec AS vector)) ASC
            ) rep
            ORDER BY rep.cosine_similarity DESC
            LIMIT :max_docs
            """
        )
        return (
            (
                await self._session.execute(
                    rep_sql,
                    {
                        "candidate_id": candidate_id,
                        "query_vec": query_vec_literal,
                        "target_source_types": target_source_types,
                        "max_docs": max_docs,
                    },
                )
            )
            .mappings()
            .all()
        )
