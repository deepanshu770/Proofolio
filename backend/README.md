# ProofFolio Backend

Multi-tenant AI portfolio & citation-grounded Hybrid RAG backend built with **FastAPI**, **PostgreSQL + pgvector**, **Redis**, **S3/MinIO**, and **Google Gemini**.

## Features & Capabilities

- **Multi-Tenant Candidate Auth & Sync**: Internal Auth.js v5 GitHub OAuth sync (`POST /api/internal/auth/github-sync`), Fernet-encrypted GitHub OAuth tokens at rest, HS256 JWT authentication, and guarded local dev auth bypass (`POST /api/internal/auth/dev-bypass`).
- **Document Ingestion & Prompt-Injection Guardrails**:
  - Resume PDF parsing (`PyMuPDF4LLM` + plain-text fallback + Gemini Vision OCR fallback for scanned PDFs), dual-layer prompt-injection sanitization, structured `CandidatePortfolioSchema` extraction, and atomic resume replacement.
  - Supporting PDFs (`research_paper`, `project_report`, `architecture_doc`) with page-preserving chunking.
  - GitHub repository Markdown sync (`README.md`, `ARCHITECTURE.md`, `docs/**/*.md`) with commit-SHA change detection.
  - Candidate-authored Career Insights (`hardest_problem`, `architecture_tradeoff`, `target_role`, `availability`, `custom`) with synchronous indexing.
- **Tenant-Isolated Hybrid RAG Chat**: Combines `pgvector` cosine similarity and PostgreSQL `tsvector` full-text search via weighted Reciprocal Rank Fusion (RRF), strict `[C#]` citation validation, deterministic refusal guardrails, and versioned Redis SSE response caching (`index_version` invalidation).
- **Agentic JD Fit & Gap Matrix**: 3-step pipeline (requirement extraction, parallel per-requirement retrieval, citation-verified synthesis) with Markdown export and Redis caching.
- **Recruiter Analytics & Observability**: Profile views, query/refusal gap tracking, cache hit rate, P50/P95 latency percentiles, `X-Request-ID` structured JSON logging with secret redaction, and optional Langfuse/OpenTelemetry tracing.

## Technology Stack

- **Runtime & Framework**: Python >=3.12, FastAPI, Uvicorn, Pydantic v2 (`pydantic-settings`)
- **Database & Vector Search**: PostgreSQL, SQLAlchemy 2.x (`asyncio`), `asyncpg`, Alembic, `pgvector`
- **Cache & Rate Limiting**: Redis (`redis[hiredis]`)
- **Object Storage**: AWS S3 / MinIO (`boto3`)
- **AI & Parsing**: `google-genai`, `pymupdf`, `pymupdf4llm`
- **Security & Observability**: `cryptography` (Fernet), `PyJWT`, `structlog`, `langfuse`, `opentelemetry-sdk`
- **Tooling**: `pytest`, `pytest-asyncio`, `ruff`, `hatchling`

## Installation & Setup

```bash
# Create and activate a Python 3.12+ virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install runtime and development dependencies
pip install -e ".[dev]"
```

## Configuration Requirements

Settings are loaded from environment variables or `.env` (checking repository root `.env` first, then local `.env`) via `app/core/config.py`:

| Variable | Required | Default / Notes |
| --- | --- | --- |
| `INTERNAL_API_SECRET` | Yes | Minimum 16 characters; guards `/api/internal/*` |
| `BACKEND_JWT_SECRET` | Yes | Minimum 16 characters; signs HS256 candidate JWTs |
| `GITHUB_TOKEN_ENCRYPTION_KEY` | Yes | Valid Fernet key for encrypting GitHub OAuth tokens |
| `DATABASE_URL` | No | `postgresql+asyncpg://prooffolio:prooffolio@localhost:5432/prooffolio` |
| `REDIS_URL` | No | `redis://localhost:6379/0` |
| `S3_ENDPOINT_URL` / `S3_PUBLIC_ENDPOINT_URL` | No | Blank for AWS S3 + IAM role; set for local MinIO |
| `S3_BUCKET_NAME` | No | `prooffolio-docs` |
| `GEMINI_API_KEY` | For AI calls | Gemini API key (`GEMINI_MAIN_MODEL`, `GEMINI_FAST_MODEL`, `GEMINI_EMBEDDING_MODEL`) |
| `DEV_AUTH_BYPASS` | No | `false` (only active when `ENVIRONMENT` is `local` or `development`) |
| `LANGFUSE_ENABLED` / `OTEL_ENABLED` | No | `false` |

## Database Migrations & Execution

```bash
# Run Alembic migrations
alembic upgrade head

# Start the development API server
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Docker build (multi-stage Python 3.12 image defined in `Dockerfile`):

```bash
docker build -t prooffolio-backend .
docker run -p 8000:8000 --env-file ../.env prooffolio-backend
```

## Testing & Code Quality

```bash
# Run the test suite (unit + integration tests)
.venv/bin/pytest

# Run static linting
.venv/bin/ruff check .

# Check formatting on refactored modules
.venv/bin/ruff format --check app tests/test_architecture_layers.py
```

Note: Integration tests in `tests/test_milestone1.py`, `tests/test_milestone2.py`, `tests/test_milestone3.py`, `tests/test_dev_auth_bypass.py`, and `tests/test_observability.py` require reachable PostgreSQL (`pgvector`), Redis, and S3/MinIO services configured via `.env`.
