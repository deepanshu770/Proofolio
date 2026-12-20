# Module Reference

## `app/domain/`
- **`app/domain/models.py`**: Immutable domain value objects (`ParsedPage`, `ChunkPayload`, `RetrievedChunk`, `GitHubMarkdownFile`, `GitHubRepoBundle`, `HealthCheckResult`).
- **`app/domain/ports.py`**: Segregated `Protocol` contracts (`ObjectStoragePort`, `EmbeddingPort`, `ResumeExtractorPort`, `PdfOcrPort`, `ChatStreamerPort`, `JDSynthesizerPort`, `GitHubProviderPort`, `CachePort`, `RetrieverPort`, `TextSanitizerPort`).

## `app/repositories/`
- **`app/repositories/candidate_repo.py`**: `CandidateRepository` (lookup by ID/slug/GitHub ID, slug uniqueness/allocation, `FOR UPDATE` locking, `index_version` bump, `profile_json` updates) and `normalize_slug`.
- **`app/repositories/document_repo.py`**: `DocumentRepository` (tenant-scoped document CRUD, status queries, source-type counts, active resume checks, chunk deletion, atomic chunk replacement).
- **`app/repositories/career_insight_repo.py`**: `CareerInsightRepository` (tenant-scoped listing and lookup for `CareerInsight`).
- **`app/repositories/analytics_repo.py`**: `AnalyticsRepository` (`AnalyticsEvent` staging and dashboard aggregation queries for summary metrics, top queries, and gap queries).
- **`app/repositories/retrieval_repo.py`**: `RetrievalRepository` (`pgvector` cosine branch, PostgreSQL `tsvector` lexical branch, and holistic resume entity chunk queries) and `SCOPE_TO_SOURCE_TYPES`.

## `app/services/`
- **`app/services/auth_service.py`**: `AuthService` (GitHub OAuth user sync, token encryption, JWT minting, dev bypass session issuance).
- **`app/services/candidate_service.py`**: `CandidateService` (candidate profile overview, profile/slug updates, analytics metric computation).
- **`app/services/document_service.py`**: `DocumentService` (resume/PDF upload validation + S3 rollback guard, document listing/deletion, GitHub repo listing/sync queueing, career insight CRUD).
- **`app/services/public_portfolio_service.py`**: `PublicPortfolioService` (published portfolio lookup, presigned download URLs, `build_starter_prompts`, profile view recording).
- **`app/services/health_service.py`**: `HealthCheckService` (aggregates Postgres `pgvector`, Redis, and S3 bucket readiness checks safely).
- **`app/services/cache.py`**: `RedisJsonCache` and `build_versioned_cache_key` (fail-open JSON/Pydantic Redis cache).
- **`app/services/analytics_logger.py`**: `AnalyticsRecorder` (isolated fail-open `AnalyticsEvent` persistence).
- **`app/services/retrieval.py`**: `HybridRetriever` and `hybrid_retrieve` (weighted RRF fusion, cosine/lexical threshold pruning, holistic resume expansion).
- **`app/services/chat.py`**: `RagChatService` and `stream_rag_chat_events` (cached Hybrid RAG SSE streaming, bracket-safe `[C#]` citation validation, deterministic refusal handling).
- **`app/services/jd_analyzer.py`**: `JDFitAnalyzerService` and `analyze_job_description` (3-step JD requirement extraction, parallel retrieval, citation-verified synthesis, Markdown fallback).
- **`app/services/chunking/`** & **`app/services/chunker.py`**:
  - `chunking/base.py`: `ChunkingStrategy` ABC, `estimate_tokens`, `truncate_label`.
  - `chunking/text_utils.py`: code-fence-safe Markdown section splitting and token-bounded block windowing.
  - `chunking/timeline.py`: inclusive employment duration parsing and work-experience timeline formatting.
  - `chunking/strategies.py`: `ResumeChunkingStrategy`, `CareerInsightChunkingStrategy`, `GitHubMarkdownChunkingStrategy`, `PdfPagesChunkingStrategy`.
  - `chunker.py`: public facade re-exporting strategies and `chunk_*` helpers.
- **`app/services/ingestion/`**:
  - `ingestion/errors.py`: `ResumeAlreadyParsingError`, `format_ingestion_error_message`.
  - `ingestion/pdf_processor.py`: `parse_pdf_with_ocr_fallback`, `sanitize_pages`, `download_parse_and_sanitize_pdf`.
  - `ingestion/document_lifecycle.py`: `assert_no_active_resume_parse`, `queue_resume_document`, `persist_chunks_and_mark_indexed`, `delete_document_and_cascade`, `delete_s3_objects_best_effort`.
  - `ingestion/pipeline.py`: `IngestionPipeline`, concrete pipelines, `IngestionPipelineFactory`.
  - `ingestion/insight_indexer.py`: `index_career_insight`.
  - `ingestion/__init__.py`: package facade exposing `ingest_resume_document`, `ingest_pdf_document`, `ingest_github_repo_document`, and test-patchable hooks.
- **`app/services/gemini.py`**: `GeminiService` (structured JSON generation with fallback, Vision OCR, per-chunk embeddings with `Semaphore(8)`, streaming chat).
- **`app/services/github_sync.py`**: `GitHubSyncService` (GitHub REST v3 client for listing repos, fetching branch HEAD SHA, and fetching target Markdown blobs).
- **`app/services/parser.py`**: PDF validation (size, MIME, extension, `%PDF-` header), `PyMuPDF4LLM` extraction, and PNG rendering.
- **`app/services/sanitizer.py`**: `sanitize_text` (strips zero-width Unicode, HTML comments, hidden CSS elements, and redacts prompt-injection directives).
- **`app/services/dev_auth.py`**: Local dev bypass guard and mock candidate bootstrap.

## `app/api/`
- **`app/api/deps.py`**: Shared FastAPI dependencies (`get_db`, `get_redis_dependency`, `get_s3_service`, `get_gemini_service`, `get_github_service`, `get_*_service`, `get_current_candidate`, `require_internal_secret`, `rate_limit`, `SSE_RESPONSE_HEADERS`).
- **`app/api/internal.py`**: `/api/internal/auth/*` endpoints.
- **`app/api/candidate.py`**: `/api/candidate/*` authenticated dashboard endpoints.
- **`app/api/public.py`**: `/api/public/u/{slug}*` zero-login recruiter endpoints.
- **`app/api/middleware.py`**: `ObservabilityMiddleware` (pure ASGI `X-Request-ID` propagation and structured access logs).

## `app/core/`, `app/models/`, `app/schemas/`
- **`app/core/`**: `config.py`, `database.py`, `exceptions.py`, `error_handlers.py`, `logging.py`, `redis_client.py`, `s3_client.py`, `security.py`, `tracing.py`, `llm_telemetry.py`.
- **`app/models/`**: `Candidate`, `Document`, `Chunk`, `CareerInsight`, `AnalyticsEvent`.
- **`app/schemas/`**: `analytics.py`, `auth.py`, `candidate.py`, `error.py`, `health.py`, `jd.py`, `portfolio.py`, `public.py`.
