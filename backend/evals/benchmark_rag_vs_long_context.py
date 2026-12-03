import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from google.genai import types
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, engine
from app.core.redis_client import close_redis_client, get_redis_client
from app.models.candidate import Candidate
from app.models.chunk import Chunk
from app.models.document import Document
from app.services.chunker import estimate_tokens
from app.services.gemini import GeminiService
from evals.run_evals import (
    _build_corpus_chunks,
    _collect_sse_chat,
    _judge_faithfulness,
    _validate_dataset_schema,
)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((pct / 100.0) * (len(ordered) - 1))))
    return ordered[idx]


def _assemble_full_corpus_text(dataset: dict[str, Any]) -> str:
    parts: list[str] = []
    for doc in dataset["corpus"]["documents"]:
        stype = doc["source_type"]
        if stype == "resume":
            parts.append("\n".join(p["text"] for p in doc["pages"]))
        elif stype == "career_insight":
            ins = doc["insight"]
            parts.append(f"## {ins['question_prompt']}\n{ins['answer_text']}")
        elif stype == "github_markdown":
            parts.append(doc["markdown"])
        else:
            parts.append("\n".join(f"[Page {p['page_number']}]\n{p['text']}" for p in doc["pages"]))
    return "\n\n".join(parts)


def _estimate_cost_per_1k(
    avg_in_tokens: float,
    avg_out_tokens: float,
    in_per_1m: float,
    out_per_1m: float,
) -> float:
    return ((avg_in_tokens * 1000.0) / 1_000_000.0) * in_per_1m + (
        (avg_out_tokens * 1000.0) / 1_000_000.0
    ) * out_per_1m


async def run_benchmark(
    dataset_path: Path,
    limit: int,
    dry_run: bool,
    in_cost_1m: float,
    out_cost_1m: float,
) -> dict[str, Any]:
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    grouped = _validate_dataset_schema(dataset)
    answerable = grouped["answerable"][:limit]
    docs_with_chunks, _ = _build_corpus_chunks(dataset)
    full_corpus_text = _assemble_full_corpus_text(dataset)
    full_corpus_tokens = estimate_tokens(full_corpus_text)

    if dry_run:
        all_chunks = [c for _, chunks in docs_with_chunks for c in chunks]
        rag_in_tokens = []
        for case in answerable:
            q_words = {w.lower() for w in case["query"].split() if len(w) > 3}
            top8 = sorted(
                all_chunks,
                key=lambda ch: sum(1 for w in q_words if w in (ch.section_label + " " + ch.content).lower()),
                reverse=True,
            )[:8]
            rag_in_tokens.append(sum(c.token_count for c in top8) + estimate_tokens(case["query"]) + 120)

        avg_rag_in = sum(rag_in_tokens) / max(1, len(rag_in_tokens))
        avg_out_est = 95.0
        return {
            "mode": "dry_run",
            "queries": len(answerable),
            "baseline_long_context": {
                "p50_ttft_ms": None,
                "p95_ttft_ms": None,
                "avg_input_tokens": full_corpus_tokens,
                "avg_output_tokens": avg_out_est,
                "cost_per_1k_queries_usd": round(
                    _estimate_cost_per_1k(full_corpus_tokens, avg_out_est, in_cost_1m, out_cost_1m), 3
                ),
                "faithfulness_score": None,
            },
            "system_hybrid_rag": {
                "p50_ttft_ms": None,
                "p95_ttft_ms": None,
                "avg_input_tokens": round(avg_rag_in, 1),
                "avg_output_tokens": avg_out_est,
                "cost_per_1k_queries_usd": round(
                    _estimate_cost_per_1k(avg_rag_in, avg_out_est, in_cost_1m, out_cost_1m), 3
                ),
                "faithfulness_score": None,
            },
        }

    settings = get_settings()
    if not settings.GEMINI_API_KEY or settings.GEMINI_API_KEY == "your_key_here":
        raise RuntimeError("Valid GEMINI_API_KEY is required for live benchmark execution.")

    gemini = GeminiService()
    client = gemini._get_client()
    cand_id = uuid.uuid4()
    slug = f"bench-{uuid.uuid4().hex[:8]}"

    try:
        async with AsyncSessionLocal() as session:
            session.add(
                Candidate(
                    id=cand_id,
                    github_id=f"gh-bench-{uuid.uuid4().hex[:8]}",
                    github_username=slug,
                    slug=slug,
                    is_published=True,
                )
            )
            await session.flush()
            for doc_meta, chunk_list in docs_with_chunks:
                doc_id = uuid.uuid4()
                session.add(
                    Document(
                        id=doc_id,
                        candidate_id=cand_id,
                        source_type=doc_meta["source_type"],
                        title=doc_meta["title"],
                        source_url=doc_meta.get("source_url"),
                        status="indexed",
                    )
                )
                await session.flush()
                vectors = await gemini.embed_texts([(c.section_label, c.content) for c in chunk_list])
                for payload, vec in zip(chunk_list, vectors, strict=True):
                    session.add(
                        Chunk(
                            candidate_id=cand_id,
                            document_id=doc_id,
                            source_type=payload.source_type,
                            section_label=payload.section_label,
                            page_number=payload.page_number,
                            content=payload.content,
                            token_count=payload.token_count,
                            embedding=vec,
                            metadata_json=payload.metadata_json,
                        )
                    )
            await session.commit()

        # Baseline A: Full-context stuffing into GEMINI_MAIN_MODEL
        base_ttft: list[float] = []
        base_in_tokens: list[int] = []
        base_out_tokens: list[int] = []
        base_faithful = 0

        for case in answerable:
            prompt = f"Candidate Corpus:\n{full_corpus_text}\n\nQuestion: {case['query']}\nAnswer factually."
            t0 = time.perf_counter()
            ttft_ms = 0.0
            chunks_txt: list[str] = []
            stream = await client.aio.models.generate_content_stream(
                model=settings.GEMINI_MAIN_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.2),
            )
            async for part in stream:
                delta = getattr(part, "text", None)
                if delta:
                    if not chunks_txt:
                        ttft_ms = (time.perf_counter() - t0) * 1000.0
                    chunks_txt.append(delta)
            answer_a = "".join(chunks_txt).strip()
            base_ttft.append(ttft_ms or (time.perf_counter() - t0) * 1000.0)
            base_in_tokens.append(full_corpus_tokens + estimate_tokens(case["query"]))
            base_out_tokens.append(estimate_tokens(answer_a))
            if any(f.lower() in answer_a.lower() for f in case.get("expected_facts", [])):
                base_faithful += 1

        # System B: ProofFolio Hybrid RAG + Redis cache
        rag_ttft: list[float] = []
        rag_in_tokens: list[int] = []
        rag_out_tokens: list[int] = []
        rag_faithful = 0

        for case in answerable:
            t0 = time.perf_counter()
            citations, answer_b, _ = await _collect_sse_chat(cand_id, case["query"], case["scope"], gemini)
            rag_ttft.append((time.perf_counter() - t0) * 1000.0)
            in_tok = sum(estimate_tokens(c["excerpt"]) for c in citations.values()) + estimate_tokens(case["query"]) + 120
            rag_in_tokens.append(in_tok)
            rag_out_tokens.append(estimate_tokens(answer_b))
            judgment = await _judge_faithfulness(gemini, case["query"], answer_b, citations)
            if judgment.is_faithful:
                rag_faithful += 1

        avg_base_in = sum(base_in_tokens) / len(base_in_tokens)
        avg_base_out = sum(base_out_tokens) / len(base_out_tokens)
        avg_rag_in = sum(rag_in_tokens) / len(rag_in_tokens)
        avg_rag_out = sum(rag_out_tokens) / len(rag_out_tokens)

        return {
            "mode": "live",
            "queries": len(answerable),
            "baseline_long_context": {
                "p50_ttft_ms": round(_percentile(base_ttft, 50), 1),
                "p95_ttft_ms": round(_percentile(base_ttft, 95), 1),
                "avg_input_tokens": round(avg_base_in, 1),
                "avg_output_tokens": round(avg_base_out, 1),
                "cost_per_1k_queries_usd": round(
                    _estimate_cost_per_1k(avg_base_in, avg_base_out, in_cost_1m, out_cost_1m), 3
                ),
                "faithfulness_score": round(base_faithful / len(answerable), 4),
            },
            "system_hybrid_rag": {
                "p50_ttft_ms": round(_percentile(rag_ttft, 50), 1),
                "p95_ttft_ms": round(_percentile(rag_ttft, 95), 1),
                "avg_input_tokens": round(avg_rag_in, 1),
                "avg_output_tokens": round(avg_rag_out, 1),
                "cost_per_1k_queries_usd": round(
                    _estimate_cost_per_1k(avg_rag_in, avg_rag_out, in_cost_1m, out_cost_1m), 3
                ),
                "faithfulness_score": round(rag_faithful / len(answerable), 4),
            },
        }
    finally:
        redis = get_redis_client()
        async for key in redis.scan_iter(match=f"rag:{cand_id}:*"):
            await redis.delete(key)
        await close_redis_client()
        async with AsyncSessionLocal() as session:
            await session.execute(delete(Candidate).where(Candidate.id == cand_id))
            await session.commit()
        await engine.dispose()


def _format_markdown(res: dict[str, Any]) -> str:
    b = res["baseline_long_context"]
    r = res["system_hybrid_rag"]

    def _fmt(val: Any, suffix: str = "") -> str:
        if val is None:
            return "N/A (dry-run)"
        if suffix == "%":
            return f"{val * 100:.1f}%"
        return f"{val}{suffix}"

    lines = [
        f"# Long-Context vs. ProofFolio Hybrid RAG Benchmark ({res['mode']}, {res['queries']} queries)",
        "",
        "| Metric | Baseline A (Full-Context Stuffing) | System B (ProofFolio Hybrid RAG) |",
        "| --- | ---: | ---: |",
        f"| p50 TTFT (ms) | {_fmt(b['p50_ttft_ms'], ' ms')} | {_fmt(r['p50_ttft_ms'], ' ms')} |",
        f"| p95 TTFT (ms) | {_fmt(b['p95_ttft_ms'], ' ms')} | {_fmt(r['p95_ttft_ms'], ' ms')} |",
        f"| Avg Input Tokens / Query | {b['avg_input_tokens']} | {r['avg_input_tokens']} |",
        f"| Avg Output Tokens / Query | {b['avg_output_tokens']} | {r['avg_output_tokens']} |",
        f"| Est. Cost / 1,000 Queries (USD) | ${b['cost_per_1k_queries_usd']:.3f} | ${r['cost_per_1k_queries_usd']:.3f} |",
        f"| Faithfulness Score | {_fmt(b['faithfulness_score'], '%')} | {_fmt(r['faithfulness_score'], '%')} |",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Benchmark Baseline Long-Context stuffing vs. ProofFolio Hybrid RAG."
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=BACKEND_DIR / "evals" / "dataset.json",
    )
    parser.add_argument("--limit", type=int, default=30, help="Number of answerable queries (default: 30).")
    parser.add_argument("--dry-run", action="store_true", help="Compute structural token & cost estimates without calling Gemini.")
    parser.add_argument("--input-cost-per-1m", type=float, default=0.15, help="Estimated USD per 1M input tokens.")
    parser.add_argument("--output-cost-per-1m", type=float, default=0.60, help="Estimated USD per 1M output tokens.")
    args = parser.parse_args()

    result = asyncio.run(
        run_benchmark(
            dataset_path=args.dataset,
            limit=args.limit,
            dry_run=args.dry_run,
            in_cost_1m=args.input_cost_per_1m,
            out_cost_1m=args.output_cost_per_1m,
        )
    )
    print(_format_markdown(result))


if __name__ == "__main__":
    main()
