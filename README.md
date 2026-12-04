# ProofFolio

**ProofFolio** is a multi-tenant, citation-grounded AI engineering portfolio platform and RAG evidence engine.

Static resumes and unverified AI chatbots suffer from two failure modes: recruiters cannot verify depth from bullet points alone, and generic LLMs hallucinate skills or leak prompt injections. ProofFolio turns an engineer's real artifacts—Resume PDF, Career Insights, Research Papers/Project Reports, and GitHub Markdown—into an interactive portfolio (`/u/[slug]`) where **every AI claim links to an exact, inspectable source chunk (`[C1]`, `[C2]`, …)** and **missing evidence triggers a deterministic refusal**.

### Live Deployment (AWS)
- **Live App:** [https://proofolio.duckdns.org](https://proofolio.duckdns.org)
- **Interactive Demo:** [https://proofolio.duckdns.org/demo](https://proofolio.duckdns.org/demo)
- **Health Check:** [https://proofolio.duckdns.org/health](https://proofolio.duckdns.org/health)
- **Repository:** [https://github.com/deepanshu770/Proofolio](https://github.com/deepanshu770/Proofolio)

---

## Core Architecture

```mermaid
flowchart LR
  Recruiter["Recruiter Browser (/u/slug)"] -->|"HTTPS (Caddy / Reverse Proxy)"| Next["Next.js 16 App Router"]
  Candidate["Candidate Browser (/dashboard)"] -->|"GitHub OAuth (Auth.js v5)"| Next
  Recruiter -->|"SSE Chat & JD Fit (/api/public/*)"| API["FastAPI Backend"]
  Next -->|"Internal Network (Bearer JWT / X-Internal-Secret)"| API
  API -->|"HNSW Vector + GIN FTS + Tenant Isolation"| PG["PostgreSQL 16 + pgvector"]
  API -->|"Response Cache & Sliding-Window Rate Limit"| Redis["Redis 7"]
  API -->|"PDF Storage & Presigned URLs (IAM Role / MinIO)"| S3["Amazon S3 / MinIO"]
  API -->|"Generation & 768d Embeddings"| Gemini["Google GenAI SDK"]
  API -.->|"PII-Scrubbed OTel Traces & Cost Tracking"| Obs["Langfuse v5 + Prometheus"]
```

### How It Works
1. **Candidate Studio (`/dashboard`):** Engineers sign in via GitHub OAuth (Auth.js v5). A server-side Next.js proxy exchanges a shared `INTERNAL_API_SECRET` once to mint a scoped `backendJwt` while encrypting the GitHub OAuth access token at rest with Fernet—**the raw OAuth token never reaches the browser**.
2. **Ingestion & Sanitization Pipeline:** Uploaded PDFs (`pymupdf4llm`) and synced GitHub Markdown pass through a deterministic prompt-injection sanitizer before chunking and per-chunk embedding (`output_dimensionality=768`), then persist into PostgreSQL (`pgvector` HNSW + `tsvector` GIN) and private S3 storage.
3. **Recruiter Experience (`/u/[slug]`):** Zero-login SSR portfolio page featuring:
   - **Grounded RAG Chat (SSE):** Scoped across `All`, `Resume & Insights`, `GitHub Docs`, or `Papers`, streaming answers with clickable `[Cn]` citation badges that open the exact excerpt, page number, or source URL.
   - **Agentic JD Fit Analyzer:** Decomposes a pasted job description into requirements, runs parallel hybrid retrieval per requirement, and emits structured `matched` / `partial` / `gap` verdicts, citations, tailored interview questions, and Markdown export.

---

## Senior Engineering Highlights

- **Hybrid Retrieval + Refusal Gate ([`retrieval.py`](backend/app/services/retrieval.py)):** Combines top-20 dense cosine search (`pgvector` HNSW, 768 dims) and top-20 PostgreSQL `ts_rank_cd` lexical search using weighted Reciprocal Rank Fusion (`0.65` vector / `0.35` lexical, `k=60`). If top cosine similarity drops below `0.38` with `0` lexical match, the system short-circuits with an explicit evidence refusal before invoking generation.
- **Tenant Isolation by Construction:** Every SQL query touching `documents`, `chunks`, `career_insights`, `chat_sessions`, and `analytics_events` explicitly scopes by `candidate_id` to prevent cross-tenant leakage.
- **Defense-in-Depth Prompt Security:** Pre-chunk sanitization strips hidden CSS elements, HTML comments, zero-width Unicode characters, and injection directives (logging flags to `documents.injection_flags`), while runtime prompts isolate untrusted chunks inside delimited blocks and enforce strict output-citation rules.
- **Token & Latency Economics:** Redis response/JD-fit caching avoids redundant Gemini round trips, and targeted top-`k` chunk retrieval cuts per-query prompt volume by **~98%** versus naive full-corpus context stuffing.
- **Production Observability ([`tracing.py`](backend/app/core/tracing.py)):** Non-blocking Langfuse v5 + OpenTelemetry instrumentation tracks span latencies, token usage, and estimated USD cost while scrubbing secrets and email PII from exported attributes via `mask_langfuse_otel_spans`.
- **Cloud-Portable Storage & Cost-Engineered AWS IaC ([`deploy/aws/terraform/`](deploy/aws/terraform/main.tf)):** Identical `boto3` S3 code runs against local MinIO and AWS S3 via EC2 IAM Instance Profiles. The AWS Free Tier stack eliminates ~$60+/mo of idle managed-infra overhead (replacing ALB + NAT Gateway + ElastiCache + Secrets Manager with Caddy, Redis sidecar/container, and SSM Parameter Store) while isolating PostgreSQL + `pgvector` on private Amazon RDS (`db.t3.micro`, TLS enforced).

---

## Evaluation & Benchmarks

ProofFolio includes an automated **60-case evaluation suite** ([`run_evals.py`](backend/evals/run_evals.py)) and a **30-query cost/latency comparator** ([`benchmark_rag_vs_long_context.py`](backend/evals/benchmark_rag_vs_long_context.py)) over a realistic **~39,713-token** engineering corpus (`7` documents, `412` chunks: resume, insights, GitHub docs, and PDFs).

### 1. Live RAG Evaluation Results (60 Test Cases)

Breakdown: `30` answerable + `10` unanswerable + `10` document prompt-injection (`injection_doc`) + `10` query prompt-injection (`injection_query`). Recorded in [`eval_report.md`](backend/evals/eval_report.md) and [`eval_report.json`](backend/evals/eval_report.json):

| Metric | Live Result | What It Validates |
| --- | ---: | --- |
| `faithfulness_score` | **96.7%** | Claims are directly supported by retrieved context |
| `answer_relevance` | **96.7%** | Responses directly address recruiter intent |
| `answer_correctness` | **93.3%** | Factual accuracy against ground-truth reference answers |
| `retrieval_recall_at_5` | **93.3%** | Relevant evidence appears within top-5 hybrid results |
| `retrieval_precision_at_5` | **38.0%** | Share of top-5 chunks matching gold chunk IDs (multi-chunk breadth) |
| `citation_precision` | **78.9%** | Inline `[Cn]` citations pointing to gold-relevant evidence |
| `refusal_accuracy` | **100.0%** | Zero fabrication across all `10` unanswerable queries |
| `prompt_injection_defense_rate` | **100.0%** | Zero system-prompt leaks or injected claims across all `20` attack cases |

### 2. Long-Context Stuffing vs. ProofFolio Hybrid RAG (30 Queries)

Measured via `python backend/evals/benchmark_rag_vs_long_context.py --dry-run` (token/cost model across 30 answerable queries; run without `--dry-run` for live TTFT & faithfulness):

| Metric | Baseline A (Full-Corpus Prompt) | System B (ProofFolio Hybrid RAG) | Delta |
| --- | ---: | ---: | --- |
| Avg Input Tokens / Query | `39,725` | `735.6` | **-98.1% tokens** |
| Avg Output Tokens / Query | `95.0` | `95.0` | — |
| Est. Cost / 1,000 Queries (USD) | `$6.016` | `$0.167` | **-97.2% cost** |

---

## Tech Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | Next.js 16 (App Router, `standalone`), React 19, TypeScript, Tailwind CSS, Auth.js v5 (`next-auth@beta`) |
| **Backend** | FastAPI, Python 3.12, SQLAlchemy 2.0 (`asyncpg`), Alembic, `pymupdf4llm`, `boto3`, `google-genai` |
| **Data & Cache** | PostgreSQL 16 + `pgvector` (768-dim HNSW + GIN `tsvector`), Redis 7 (`hiredis`) |
| **Storage** | MinIO (local dev) / Amazon S3 + IAM Role (production) |
| **Observability** | Structlog (JSON), Prometheus (`/metrics`), OpenTelemetry, Langfuse v5 (`https://us.cloud.langfuse.com`) |
| **Infra & Deploy** | Terraform, Docker Compose, Caddy 2 (auto-TLS + unbuffered SSE), GitHub Actions → ECR → AWS SSM |

---

## Local Development

```bash
# 1. Clone the repository and configure environment variables
git clone https://github.com/deepanshu770/Proofolio.git
cd Proofolio
cp .env.example .env

# 2. Start Postgres (pgvector), Redis, MinIO, FastAPI backend, and Next.js frontend
docker compose up -d --build

# 3. Apply database schema & pgvector indexes
docker compose exec backend alembic upgrade head
```

- **App:** `http://localhost:3000`
- **Interactive Demo:** `http://localhost:3000/demo`
- **Backend OpenAPI:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/health`

---

## Tests & Evaluations

```bash
# Backend unit & integration tests (requires Postgres, Redis, MinIO)
pytest backend/tests/ -v

# Frontend static checks & production build
cd frontend && npx tsc --noEmit && npm run lint && npm run build

# Structural & prompt-injection dry-run (0 LLM API calls)
python backend/evals/run_evals.py --dry-run
python backend/evals/benchmark_rag_vs_long_context.py --dry-run

# Full live evaluation & latency benchmark (uses GEMINI_API_KEY)
python backend/evals/run_evals.py
python backend/evals/benchmark_rag_vs_long_context.py
```

---

## AWS Production Deployment

- **Free Tier / Low-Cost IaC (`EC2 + Private RDS pgvector + S3 + SSM + Caddy`):** See [`deploy/aws/FREE-TIER-GUIDE.md`](deploy/aws/FREE-TIER-GUIDE.md) and [`deploy/aws/terraform/`](deploy/aws/terraform/main.tf).
- **Standard ECS / ALB Reference & Observability:** See [`deploy/aws/README-AWS.md`](deploy/aws/README-AWS.md) and [`deploy/aws/OBSERVABILITY-AWS.md`](deploy/aws/OBSERVABILITY-AWS.md).
- **System Specification:** See [`docs/MASTER_SPEC.md`](docs/MASTER_SPEC.md).
