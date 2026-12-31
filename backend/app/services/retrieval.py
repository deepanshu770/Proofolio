"""Tenant-isolated Hybrid RAG retriever combining pgvector cosine search and PostgreSQL FTS."""

import re
from collections.abc import Sequence
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tracing import get_tracer
from app.domain.models import RetrievedChunk
from app.domain.ports import EmbeddingPort
from app.repositories.retrieval_repo import SCOPE_TO_SOURCE_TYPES, RetrievalRepository
from app.schemas.public import ChatScope
from app.services.gemini import GeminiService

MIN_COSINE_RELEVANCE = 0.38
RRF_K = 60
VECTOR_WEIGHT = 0.65
LEXICAL_WEIGHT = 0.35
BRANCH_LIMIT = 20
HOLISTIC_RESUME_LIMIT = 20
PER_DOC_REPRESENTATIVE_LIMIT = 15

_HOLISTIC_QUERY_RE = re.compile(
    r"\b(?:years?|experience|work\s+history|career|timeline|background|overview|"
    r"summary|education|degree|compan(?:y|ies)|roles?|worked|projects?|"
    r"papers?|publications?|research|repos?(?:itories)?|how\s+many|total|count|list)\b",
    re.IGNORECASE,
)
_INVENTORY_QUERY_RE = re.compile(
    r"\b(?:projects?|repos?(?:itories)?|papers?|publications?|published)\b",
    re.IGNORECASE,
)
_ARTIFACT_COUNT_FALLBACK_RE = re.compile(
    r"\b(?:how\s+many|total(?:\s+number\s+of)?|count(?:\s+of)?|number\s+of|list|all|what|any)\b"
    r".*\b(?:projects?|repos?(?:itories)?|research\s+papers?|papers?|publications?)\b",
    re.IGNORECASE,
)
_PAPER_MENTION_RE = re.compile(
    r"\b(?:research\s+papers?|papers?|publications?|published)\b",
    re.IGNORECASE,
)
_PROJECT_MENTION_RE = re.compile(
    r"\b(?:projects?|repos?(?:itories)?)\b",
    re.IGNORECASE,
)

__all__ = [
    "BRANCH_LIMIT",
    "HOLISTIC_RESUME_LIMIT",
    "LEXICAL_WEIGHT",
    "MIN_COSINE_RELEVANCE",
    "PER_DOC_REPRESENTATIVE_LIMIT",
    "RRF_K",
    "SCOPE_TO_SOURCE_TYPES",
    "VECTOR_WEIGHT",
    "HybridRetriever",
    "RetrievedChunk",
    "build_portfolio_inventory_chunk",
    "hybrid_retrieve",
]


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


def fuse_and_prune_rrf(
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


def _clean_inventory_field(value: Any, max_len: int = 180) -> str:
    """Normalize whitespace and clamp an inventory metadata field."""
    cleaned = " ".join(str(value or "").split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[:max_len].rsplit(" ", 1)[0] + "…"


def _format_resume_inventory_lines(profile_json: dict[str, Any]) -> tuple[list[str], bool]:
    """Format resume project and publication inventory lines from `profile_json`."""
    lines: list[str] = []
    raw_projects = profile_json.get("projects") or []
    projects = [p for p in raw_projects if isinstance(p, dict)]
    lines.append(f"Resume Projects ({len(projects)}):")
    if projects:
        for proj in projects:
            name = _clean_inventory_field(proj.get("name") or "Untitled Project", 120)
            tagline = _clean_inventory_field(proj.get("tagline") or "", 140)
            techs = ", ".join(
                _clean_inventory_field(t, 40)
                for t in (proj.get("technologies") or [])
                if str(t).strip()
            )
            repo_url = _clean_inventory_field(proj.get("repo_url") or "", 120)
            entry = f"- {name}"
            if tagline:
                entry += f": {tagline}"
            if techs:
                entry += f" | Technologies: {techs}"
            if repo_url:
                entry += f" | Repo: {repo_url}"
            lines.append(entry)
    else:
        lines.append("- None listed in resume.")

    raw_pubs = profile_json.get("publications_or_achievements") or []
    pubs = [_clean_inventory_field(item, 220) for item in raw_pubs if str(item).strip()]
    lines.append(
        f"Resume Publications & Achievements ({len(pubs)} entries — may include awards alongside papers):"
    )
    if pubs:
        lines.extend(f"- {item}" for item in pubs)
    else:
        lines.append("- None listed in resume.")

    return lines, bool(projects or pubs)


def _format_document_inventory_lines(
    scope: ChatScope,
    indexed_docs: Sequence[dict[str, Any]],
) -> tuple[list[str], bool]:
    """Format indexed GitHub repository and PDF document inventory lines within `scope`."""
    lines: list[str] = []
    has_docs = False

    if scope in ("all", "github"):
        gh_docs = [d for d in indexed_docs if d.get("source_type") == "github_markdown"]
        has_docs = has_docs or bool(gh_docs)
        lines.append(f"Indexed GitHub Repositories ({len(gh_docs)}):")
        if gh_docs:
            for doc in gh_docs:
                repo = _clean_inventory_field(doc.get("github_repo") or doc.get("title") or "unknown", 120)
                url = _clean_inventory_field(doc.get("source_url") or "", 160)
                lines.append(f"- {repo}" + (f" ({url})" if url else ""))
        else:
            lines.append("- None indexed.")

    if scope in ("all", "papers"):
        paper_docs = [d for d in indexed_docs if d.get("source_type") == "research_paper"]
        report_docs = [d for d in indexed_docs if d.get("source_type") == "project_report"]
        arch_docs = [d for d in indexed_docs if d.get("source_type") == "architecture_doc"]
        has_docs = has_docs or bool(paper_docs or report_docs or arch_docs)

        lines.append(f"Indexed Research Paper PDFs ({len(paper_docs)}):")
        if paper_docs:
            for doc in paper_docs:
                title = _clean_inventory_field(doc.get("title") or "Untitled Paper", 180)
                linked = _clean_inventory_field(doc.get("linked_project_name") or "", 100)
                url = _clean_inventory_field(doc.get("source_url") or "", 160)
                details = [part for part in (f"Project: {linked}" if linked else "", url) if part]
                lines.append(f"- {title}" + (f" ({'; '.join(details)})" if details else ""))
        else:
            lines.append("- None indexed.")

        if report_docs:
            lines.append(f"Indexed Project Report PDFs ({len(report_docs)}):")
            for doc in report_docs:
                lines.append(f"- {_clean_inventory_field(doc.get('title') or 'Untitled', 180)}")

        if arch_docs:
            lines.append(f"Indexed Architecture Doc PDFs ({len(arch_docs)}):")
            for doc in arch_docs:
                lines.append(f"- {_clean_inventory_field(doc.get('title') or 'Untitled', 180)}")

    return lines, has_docs


def build_portfolio_inventory_chunk(
    *,
    candidate_id: UUID,
    scope: ChatScope,
    profile_json: dict[str, Any],
    indexed_docs: Sequence[dict[str, Any]],
) -> RetrievedChunk | None:
    """Build a synthetic, citation-addressable inventory chunk for counting/listing queries."""
    lines: list[str] = []
    has_resume_items = False
    if scope in ("all", "resume_insights"):
        resume_lines, has_resume_items = _format_resume_inventory_lines(profile_json)
        lines.extend(resume_lines)

    doc_lines, has_doc_items = _format_document_inventory_lines(scope, indexed_docs)
    lines.extend(doc_lines)

    if not (has_resume_items or has_doc_items):
        return None

    return RetrievedChunk(
        chunk_id=uuid5(NAMESPACE_URL, f"prooffolio:inventory:{candidate_id}:{scope}"),
        document_id=uuid5(NAMESPACE_URL, f"prooffolio:inventory-doc:{candidate_id}"),
        source_type="portfolio_inventory",
        section_label="Portfolio Inventory (Verified Index)",
        page_number=None,
        content="\n".join(lines),
        source_url=None,
        cosine_similarity=1.0,
        lexical_rank=0.0,
        rrf_score=0.0,
    )


def _has_relevant_inventory_for_fallback(
    query: str,
    scope: ChatScope,
    profile_json: dict[str, Any],
    indexed_docs: Sequence[dict[str, Any]],
) -> bool:
    """Return True if the candidate holds indexed items matching an artifact-count fallback query."""
    wants_papers = bool(_PAPER_MENTION_RE.search(query))
    wants_projects = bool(_PROJECT_MENTION_RE.search(query))

    if wants_papers:
        has_paper_docs = scope in ("all", "papers") and any(
            d.get("source_type") == "research_paper" for d in indexed_docs
        )
        has_resume_pubs = scope in ("all", "resume_insights") and any(
            str(item).strip() for item in (profile_json.get("publications_or_achievements") or [])
        )
        if has_paper_docs or has_resume_pubs:
            return True

    if wants_projects:
        has_resume_projects = scope in ("all", "resume_insights") and any(
            isinstance(p, dict) for p in (profile_json.get("projects") or [])
        )
        has_github_docs = scope in ("all", "github") and any(
            d.get("source_type") == "github_markdown" for d in indexed_docs
        )
        has_report_docs = scope in ("all", "papers") and any(
            d.get("source_type") == "project_report" for d in indexed_docs
        )
        if has_resume_projects or has_github_docs or has_report_docs:
            return True

    return False


class HybridRetriever:
    """Coordinates query embedding, pgvector + FTS search, RRF fusion, and holistic expansion."""

    def __init__(
        self,
        *,
        repository: RetrievalRepository,
        embedder: EmbeddingPort,
    ) -> None:
        """Bind the retrieval SQL repository and embedding provider."""
        self._repo = repository
        self._embedder = embedder

    async def _expand_holistic_resume_chunks(
        self,
        candidate_id: UUID,
        query_vec_literal: str,
        selected: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Augment holistic career/timeline/project queries with structured resume entity chunks."""
        seen_ids = {c.chunk_id for c in selected}
        extra_rows = await self._repo.fetch_holistic_resume_rows(
            candidate_id=candidate_id,
            query_vec_literal=query_vec_literal,
            limit=HOLISTIC_RESUME_LIMIT,
        )

        expanded = list(selected)
        cap = max(top_k, HOLISTIC_RESUME_LIMIT)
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

    async def _append_inventory_and_doc_representatives(
        self,
        *,
        candidate_id: UUID,
        query_vec_literal: str,
        scope: ChatScope,
        selected: list[RetrievedChunk],
        preloaded_inventory: tuple[dict[str, Any], list[dict[str, Any]]] | None = None,
    ) -> list[RetrievedChunk]:
        """Add per-document representative chunks and a grounded inventory chunk for count queries."""
        expanded = list(selected)
        seen_ids = {c.chunk_id for c in expanded}

        rep_rows = await self._repo.fetch_per_document_representative_rows(
            candidate_id=candidate_id,
            query_vec_literal=query_vec_literal,
            scope=scope,
            max_docs=PER_DOC_REPRESENTATIVE_LIMIT,
        )
        for row in rep_rows:
            cid = row["chunk_id"]
            if cid in seen_ids:
                continue
            seen_ids.add(cid)
            expanded.append(_row_to_chunk(row))

        profile_json, indexed_docs = (
            preloaded_inventory
            if preloaded_inventory is not None
            else await self._repo.fetch_candidate_inventory_data(
                candidate_id=candidate_id,
                scope=scope,
            )
        )
        inventory_chunk = build_portfolio_inventory_chunk(
            candidate_id=candidate_id,
            scope=scope,
            profile_json=profile_json,
            indexed_docs=indexed_docs,
        )
        if inventory_chunk is not None and inventory_chunk.chunk_id not in seen_ids:
            expanded.append(inventory_chunk)

        return expanded

    async def _try_inventory_fallback(
        self,
        *,
        candidate_id: UUID,
        cleaned_query: str,
        query_vec_literal: str,
        scope: ChatScope,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """Rescue pure artifact-count queries when standard semantic/lexical matching finds zero hits."""
        if not _ARTIFACT_COUNT_FALLBACK_RE.search(cleaned_query):
            return []

        profile_json, indexed_docs = await self._repo.fetch_candidate_inventory_data(
            candidate_id=candidate_id,
            scope=scope,
        )
        if not _has_relevant_inventory_for_fallback(cleaned_query, scope, profile_json, indexed_docs):
            return []

        selected: list[RetrievedChunk] = []
        if scope in ("all", "resume_insights"):
            selected = await self._expand_holistic_resume_chunks(
                candidate_id, query_vec_literal, selected, top_k
            )
        return await self._append_inventory_and_doc_representatives(
            candidate_id=candidate_id,
            query_vec_literal=query_vec_literal,
            scope=scope,
            selected=selected,
            preloaded_inventory=(profile_json, indexed_docs),
        )

    async def retrieve(
        self,
        candidate_id: UUID,
        query: str,
        *,
        scope: ChatScope = "all",
        top_k: int = 8,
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

            query_vec_literal = _format_pgvector(await self._embedder.embed_query(cleaned_query))

            vec_rows, lex_rows = await self._repo.fetch_hybrid_branches(
                candidate_id=candidate_id,
                query_vec_literal=query_vec_literal,
                cleaned_query=cleaned_query,
                scope=scope,
                branch_limit=BRANCH_LIMIT,
            )
            max_cosine = max((float(row["cosine_similarity"]) for row in vec_rows), default=0.0)

            selected: list[RetrievedChunk] = []
            if (vec_rows or lex_rows) and (max_cosine >= MIN_COSINE_RELEVANCE or lex_rows):
                selected = fuse_and_prune_rrf(vec_rows, lex_rows, top_k)

            if not selected:
                if allow_holistic_expansion:
                    fallback_chunks = await self._try_inventory_fallback(
                        candidate_id=candidate_id,
                        cleaned_query=cleaned_query,
                        query_vec_literal=query_vec_literal,
                        scope=scope,
                        top_k=top_k,
                    )
                    if fallback_chunks:
                        _record_retrieval_success(
                            ret_obs,
                            fallback_chunks,
                            vec_count=len(vec_rows),
                            lex_count=len(lex_rows),
                            max_cosine=max_cosine,
                        )
                        return fallback_chunks

                reason = (
                    "no_chunks"
                    if not vec_rows and not lex_rows
                    else "below_threshold"
                )
                return _record_retrieval_refusal(
                    ret_obs, refusal_reason_out, reason, max_cosine=max_cosine
                )

            if allow_holistic_expansion:
                if scope in ("all", "resume_insights") and _HOLISTIC_QUERY_RE.search(cleaned_query):
                    selected = await self._expand_holistic_resume_chunks(
                        candidate_id, query_vec_literal, selected, top_k
                    )
                if _INVENTORY_QUERY_RE.search(cleaned_query):
                    selected = await self._append_inventory_and_doc_representatives(
                        candidate_id=candidate_id,
                        query_vec_literal=query_vec_literal,
                        scope=scope,
                        selected=selected,
                    )

            _record_retrieval_success(
                ret_obs,
                selected,
                vec_count=len(vec_rows),
                lex_count=len(lex_rows),
                max_cosine=max_cosine,
            )
            return selected


async def hybrid_retrieve(
    session: AsyncSession,
    candidate_id: UUID,
    query: str,
    scope: ChatScope = "all",
    top_k: int = 8,
    gemini_service: EmbeddingPort | None = None,
    refusal_reason_out: list[str] | None = None,
    allow_holistic_expansion: bool = False,
) -> list[RetrievedChunk]:
    """Run tenant-isolated pgvector + PostgreSQL tsvector retrieval with weighted RRF."""
    retriever = HybridRetriever(
        repository=RetrievalRepository(session),
        embedder=gemini_service or GeminiService(),
    )
    return await retriever.retrieve(
        candidate_id=candidate_id,
        query=query,
        scope=scope,
        top_k=top_k,
        refusal_reason_out=refusal_reason_out,
        allow_holistic_expansion=allow_holistic_expansion,
    )
