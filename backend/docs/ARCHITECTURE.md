# System Architecture

## Overview

The ProofFolio backend follows a **Layered Architecture combined with Ports & Adapters (Hexagonal boundaries)** tailored for an asynchronous FastAPI + SQLAlchemy + pgvector service. The design cleanly separates HTTP transport concerns, application orchestration, pure domain contracts, data-access repositories, and external infrastructure adapters.

## Layer Responsibilities

```
app/
├── api/            # Presentation / HTTP Transport (FastAPI routers, middleware, DI)
├── services/       # Application Use Cases & Domain Services (orchestration, RAG, ingestion, chunking)
├── domain/         # Pure Domain Contracts (segregated Protocol ports & immutable value objects)
├── repositories/   # Persistence & Search Adapters (SQLAlchemy ORM, pgvector, PostgreSQL FTS)
├── models/         # SQLAlchemy ORM table mappings (PostgreSQL schema)
├── schemas/        # Pydantic API DTOs and structured LLM output schemas
└── core/           # Cross-cutting infrastructure (config, DB pool, Redis, S3, security, errors, telemetry)
```

### 1. API Layer (`app/api/`)
- **Responsibility**: HTTP request parsing, authentication (`get_current_candidate`, `require_internal_secret`), sliding-window IP rate limiting, SSE `StreamingResponse` framing, and delegating to application services.
- **Constraint**: Routers never construct SQLAlchemy queries, manipulate S3 objects directly, or import peer routers (`public.py` and `candidate.py` both consume shared dependencies from `app/api/deps.py`).

### 2. Application & Domain Services (`app/services/`)
- **Responsibility**: Business workflows and use-case orchestration:
  - `AuthService`, `CandidateService`, `DocumentService`, `PublicPortfolioService`, `HealthCheckService`
  - `RagChatService`, `JDFitAnalyzerService`, `HybridRetriever`
  - `IngestionPipeline` hierarchy (`app/services/ingestion/`) and `ChunkingStrategy` hierarchy (`app/services/chunking/`)
  - Shared fail-open `RedisJsonCache` and `AnalyticsRecorder`
- **Constraint**: High-level services depend on segregated `Protocol` ports (`app/domain/ports.py`) and repositories (`app/repositories/`) rather than raw driver APIs.

### 3. Domain Layer (`app/domain/`)
- **Responsibility**: Pure Python `Protocol` ports (`ObjectStoragePort`, `EmbeddingPort`, `ResumeExtractorPort`, `PdfOcrPort`, `ChatStreamerPort`, `JDSynthesizerPort`, `GitHubProviderPort`, `CachePort`, `RetrieverPort`, `TextSanitizerPort`) and frozen dataclasses (`ParsedPage`, `ChunkPayload`, `RetrievedChunk`, `GitHubMarkdownFile`, `GitHubRepoBundle`, `HealthCheckResult`).
- **Constraint**: Zero imports from `fastapi`, `sqlalchemy`, `boto3`, `redis`, or `google.genai`. Enforced automatically by `tests/test_architecture_layers.py`.

### 4. Repository Layer (`app/repositories/`)
- **Responsibility**: All database queries, row-level locks (`FOR UPDATE`), `pgvector` cosine similarity SQL, PostgreSQL `tsvector` lexical search, and analytics SQL aggregations (`percentile_cont`, grouped counts).
- **Constraint**: Repositories accept an `AsyncSession` and return ORM entities, domain rows, or schema summaries without committing HTTP-level error messages or managing external HTTP/S3 calls.

### 5. Core & Infrastructure (`app/core/`)
- **Responsibility**: Environment configuration (`Settings`), async SQLAlchemy engine/session factory, Redis pool, `S3StorageService`, Fernet/JWT security helpers, structured logging with secret redaction, centralized exception handlers, and Langfuse/OpenTelemetry tracing.

## Dependency Direction

All dependencies point **inward** toward domain contracts and schemas:

- `app/api/*` -> `app/services/*`, `app/schemas/*`, `app/core/*`
- `app/services/*` -> `app/domain/*`, `app/repositories/*`, `app/schemas/*`, `app/core/*`
- `app/repositories/*` -> `app/models/*`, `app/domain/models.py`, `app/schemas/*`, `app/core/exceptions.py`
- `app/domain/*` -> Python stdlib + `app/schemas/*` only (no external driver dependencies)

## Architectural Decisions Summary

1. **Structural Subtyping (`typing.Protocol`) for Ports**: Allows concrete services (`GeminiService`, `S3StorageService`, `GitHubSyncService`) and lightweight test doubles to satisfy segregated contracts without forced inheritance boilerplate.
2. **Facade Modules for Zero-Breakage Migration**: `app/services/chunker.py`, `app/services/ingestion/__init__.py`, `app/services/chat.py`, `app/services/jd_analyzer.py`, `app/services/retrieval.py`, and `app/api/candidate.py` preserve existing public signatures and test monkeypatch hooks while delegating to modular classes.
3. **Tenant Isolation at Every Query Boundary**: Every repository method accepting `candidate_id` scopes `WHERE candidate_id = :candidate_id` (and joins `documents.candidate_id = chunks.candidate_id` in hybrid retrieval).
