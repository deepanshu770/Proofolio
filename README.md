# ProofFolio

**ProofFolio** is a multi-tenant, citation-grounded AI portfolio platform and evidence engine for engineers. Candidates ingest their Resume PDF, Career Insights, Research Papers/Project PDFs, and GitHub Markdown documentation; recruiters land on a zero-login SSR portfolio (`/u/[slug]`) featuring structured career data, streaming Hybrid RAG chat with clickable `[C1]` citation inspection, and an Agentic Job Description (JD) Fit & Gap Matrix.

## Architecture

```mermaid
flowchart LR
  Recruiter["Recruiter Browser (/u/slug)"] -->|SSR & Auth Proxy| Next["Next.js 15 App Router"]
  Candidate["Candidate Browser (/dashboard)"] -->|GitHub OAuth (Auth.js v5)| Next
  Next -->|X-Internal-Secret / Bearer JWT| API["FastAPI Backend"]
  Recruiter -->|SSE Chat & JD Fit| API
  API --> PG["PostgreSQL 16 + pgvector (HNSW + tsvector GIN)"]
  API --> Redis["Redis 7 (RAG/JD Cache + Sliding-Window Rate Limit)"]
  API --> S3["MinIO / AWS S3 (PDF Storage + Presigned URLs)"]
  API --> Gemini["Google GenAI SDK (gemini-3.8-flash, gemini-3.5-flash-lite, gemini-embedding-2)"]
```

## Key Capabilities

- **Multi-Tenant Hybrid RAG (`pgvector` + `tsvector` + RRF):** Top-20 dense cosine + top-20 PostgreSQL `ts_rank_cd` fused with weighted Reciprocal Rank Fusion (`0.65` dense / `0.35` lexical), strictly isolated by `candidate_id`, with a `< 0.38` cosine + `0` lexical refusal gate.
- **Prompt-Injection Defense:** Deterministic pre-chunk sanitizer strips zero-width Unicode chars, HTML comments, hidden CSS spans, and directive lines (`[REDACTED_DIRECTIVE]`), auditing flags in `documents.injection_flags` and isolating retrieved chunks in `[CHUNK]` blocks.
- **Citation Inspector & JD Fit Matrix:** Clickable `[Cn]` badges open a slide-over drawer showing exact source labels, page numbers/GitHub links, and excerpts. JD Fit runs parallel per-requirement retrieval and generates concise fit verdicts, gaps, interview questions, and Markdown exports.
- **Portability:** Identical `boto3` S3 code runs against local MinIO (`S3_ENDPOINT_URL=http://minio:9000`) and AWS S3 + IAM Roles (`S3_ENDPOINT_URL=""`).

## Local Development Setup

```bash
# 1. Copy environment contract and configure secrets / GEMINI_API_KEY / GitHub OAuth keys
cp .env.example .env

# 2. Start full stack (Postgres + pgvector, Redis, MinIO, FastAPI backend, Next.js frontend)
docker compose up -d --build

# 3. Apply database migrations
cd backend && alembic upgrade head
```

- Frontend: `http://localhost:3000`
- Backend OpenAPI Docs: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

## Running Tests

```bash
# Backend unit & integration tests (requires Postgres, Redis, MinIO up)
pytest backend/tests/ -v

# Frontend lint & build
cd frontend && npm run lint && npm run build
```

## Evaluation & Benchmark Results

Run the automated 60-case evaluation suite and 30-query Long-Context vs. Hybrid RAG benchmark:

```bash
# Structural & injection defense dry-run (no Gemini API spend)
python backend/evals/run_evals.py --dry-run
python backend/evals/benchmark_rag_vs_long_context.py --dry-run

# Full live evaluation & benchmark (requires GEMINI_API_KEY + running Postgres/Redis)
python backend/evals/run_evals.py
python backend/evals/benchmark_rag_vs_long_context.py
```

### Evaluation Metrics (`backend/evals/run_evals.py`)

| Metric | Dry-Run (Structural) | Live Run (Paste CLI Output) |
| --- | ---: | ---: |
| Corpus Size | ~39,713 tokens (7 docs) | ~39,713 tokens (7 docs) |
| `retrieval_recall_at_5` | *See `--dry-run` lexical baseline* | `_TBD_` |
| `faithfulness_score` | `N/A` | `_TBD_` |
| `citation_precision` | `N/A` | `_TBD_` |
| `refusal_accuracy` | `N/A` | `_TBD_` |
| `prompt_injection_defense_rate` (doc + query) | `100.0%` (10/10 doc) | `_TBD_` |

### Long-Context vs. Hybrid RAG Benchmark (`backend/evals/benchmark_rag_vs_long_context.py`)

| Metric | Baseline A (Full-Context Stuffing) | System B (ProofFolio Hybrid RAG) |
| --- | ---: | ---: |
| p50 / p95 TTFT (ms) | `_TBD_` | `_TBD_` |
| Avg Input Tokens / Query | ~39,713 | ~2,000–3,500 (top-8 chunks) |
| Est. Cost / 1,000 Queries (USD) | *See CLI output* | *~90%+ input token reduction* |
| Faithfulness Score | `_TBD_` | `_TBD_` |

## AWS Deployment

See [deploy/aws/README-AWS.md](deploy/aws/README-AWS.md) and [deploy/aws/docker-compose.prod.yml](deploy/aws/docker-compose.prod.yml).
