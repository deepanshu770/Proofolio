"""Repository for tenant-isolated pgvector cosine and PostgreSQL FTS retrieval queries."""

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
        params: dict[str, Any] = {
            "candidate_id": candidate_id,
            "query_vec": query_vec_literal,
            "query_text": cleaned_query,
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

        vec_rows = (await self._session.execute(vector_sql, params)).mappings().all()
        lex_rows = (await self._session.execute(lexical_sql, params)).mappings().all()
        return vec_rows, lex_rows

    async def fetch_holistic_resume_rows(
        self,
        *,
        candidate_id: UUID,
        query_vec_literal: str,
        limit: int = 8,
    ) -> Sequence[Any]:
        """Fetch structured resume entity chunks (`experience`, `summary_skills`, `education`)."""
        holistic_sql = text(
            f"""
            SELECT {_CHUNK_PROJECTION}
            FROM chunks c
            JOIN documents d
              ON d.id = c.document_id
             AND d.candidate_id = c.candidate_id
            WHERE c.candidate_id = :candidate_id
              AND c.source_type = 'resume'
              AND c.metadata_json->>'entity_type' IN ('experience', 'summary_skills', 'education')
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
