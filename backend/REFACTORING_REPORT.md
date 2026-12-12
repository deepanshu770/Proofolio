# Refactoring Report

## 1. Summary of Original Architectural Problems

1. **Oversized God Modules (SRP Violations)**:
   - `app/api/candidate.py` (725 lines) mixed HTTP routing, SQLAlchemy ORM queries, complex analytics aggregations (`percentile_cont`), S3 upload/rollback compensation, GitHub token decryption, and shared FastAPI dependency factories.
   - `app/services/ingestion.py` (1,040 lines) combined domain exceptions, error formatting, DB lifecycle queries, PDF OCR fallback, dual-layer sanitization, Template Method pipelines, and synchronous insight indexing.
   - `app/services/chunker.py` (801 lines) combined token estimation, Markdown/code-fence block windowing, date-period timeline math, and all four `ChunkingStrategy` implementations.
2. **Improper Peer-Router & Cross-Module Coupling**:
   - `app/api/public.py` imported `get_gemini_service` and `get_s3_service` directly from peer router `app/api/candidate.py`.
   - `app/core/tracing.py` imported private `_scrub_string` from `app/core/logging.py`.
   - `app/main.py` embedded infrastructure driver exception handling (`SQLAlchemyError`, `RedisError`, `BotoCoreError`, `ClientError`) directly in the `/health` route handler.
3. **Duplicated Logic (DRY Violations)**:
   - Versioned SHA-256 cache key generation and fail-open Redis JSON read/write error handling were duplicated across `app/services/chat.py` and `app/services/jd_analyzer.py`.
   - Best-effort `AnalyticsEvent` persistence (`try/except SQLAlchemyError`) was duplicated across `chat.py`, `jd_analyzer.py`, and `public.py`.
   - Chunk SQL column projections were duplicated across vector, lexical, and holistic queries in `app/services/retrieval.py`.
4. **Lack of Abstraction Boundaries (DIP / ISP)**:
   - Services and routes depended directly on concrete infrastructure classes (`GeminiService`, `S3StorageService`, `GitHubSyncService`, `AsyncSessionLocal`, `aioredis.Redis`) rather than narrow capability protocols or repositories.

## 2. Major Changes Implemented

- **Introduced Pure Domain Layer (`app/domain/`)**:
  - `app/domain/ports.py`: Segregated `@runtime_checkable Protocol` contracts (`ObjectStoragePort`, `EmbeddingPort`, `ResumeExtractorPort`, `PdfOcrPort`, `ChatStreamerPort`, `JDSynthesizerPort`, `GitHubProviderPort`, `CachePort`, `RetrieverPort`, `TextSanitizerPort`).
  - `app/domain/models.py`: Immutable value objects (`ParsedPage`, `ChunkPayload`, `RetrievedChunk`, `GitHubMarkdownFile`, `GitHubRepoBundle`, `HealthCheckResult`).
- **Extracted Data-Access Repository Layer (`app/repositories/`)**:
  - `CandidateRepository`, `DocumentRepository`, `CareerInsightRepository`, `AnalyticsRepository`, `RetrievalRepository`.
- **Modularized Chunking & Ingestion Packages**:
  - Split `chunker.py` into `app/services/chunking/{base.py,text_utils.py,timeline.py,strategies.py}` with `app/services/chunker.py` as a clean facade.
  - Split `ingestion.py` into `app/services/ingestion/{errors.py,pdf_processor.py,document_lifecycle.py,pipeline.py,insight_indexer.py,__init__.py}`.
  - Added `IngestionPipelineFactory` for centralized pipeline construction.
- **Extracted Shared Cross-Cutting Services & Application Use-Case Services**:
  - `app/services/cache.py` (`RedisJsonCache`, `build_versioned_cache_key`)
  - `app/services/analytics_logger.py` (`AnalyticsRecorder`)
  - `app/services/health_service.py` (`HealthCheckService`)
  - `app/services/auth_service.py` (`AuthService`)
  - `app/services/candidate_service.py` (`CandidateService`)
  - `app/services/document_service.py` (`DocumentService`)
  - `app/services/public_portfolio_service.py` (`PublicPortfolioService`)
- **Refactored Core RAG Services**:
  - Decomposed `app/services/chat.py` around `RagChatService` with dedicated helper methods for cache hits, retrieval, token streaming, error emission, and turn finalization.
  - Refactored `app/services/jd_analyzer.py` around `JDFitAnalyzerService` using `RedisJsonCache` and `AnalyticsRecorder`.
  - Refactored `app/services/retrieval.py` around `HybridRetriever` + `RetrievalRepository`.
- **Decoupled API Routers & Core Helpers**:
  - Centralized shared FastAPI dependency factories in `app/api/deps.py`; `app/api/public.py` no longer imports from `app/api/candidate.py`.
  - Slimmed `app/api/internal.py` (110 -> 36 lines), `app/api/public.py` (181 -> 90 lines), `app/api/candidate.py` (725 -> 315 lines), and `app/main.py` (104 -> 78 lines).
  - Promoted `scrub_secrets` in `app/core/logging.py` and replaced model-pricing conditionals in `app/core/llm_telemetry.py` with `_build_pricing_table()`.

## 3. SOLID Principles Applied & Locations

- **Single Responsibility Principle (SRP)**:
  - HTTP routing separated from DB queries & orchestration (`app/api/*` -> `app/services/*_service.py` -> `app/repositories/*`).
  - `app/services/chunking/*` separates token/windowing utilities, timeline math, and concrete strategies.
  - `app/services/ingestion/*` separates errors, PDF/OCR processing, DB/S3 lifecycle, insight indexing, and Template Method orchestration.
  - `app/services/health_service.py` isolates dependency readiness probing from `app/main.py`.
- **Open/Closed Principle (OCP)**:
  - `ChunkingStrategy` (`app/services/chunking/base.py`) and `IngestionPipeline` (`app/services/ingestion/pipeline.py`) support new source types via new subclasses without altering existing pipeline control flow.
  - `_build_pricing_table()` (`app/core/llm_telemetry.py`) uses a lookup mapping instead of branching `if/elif` chains.
- **Liskov Substitution Principle (LSP)**:
  - Concrete `IngestionPipeline` subclasses (`ResumeIngestionPipeline`, `SupportingPdfIngestionPipeline`, `GitHubRepoIngestionPipeline`) honor the base template contract (`_prepare_chunks`, `_build_trace_input`, `_persist_results`) without surprising side effects.
  - All adapter implementations (`S3StorageService`, `GeminiService`, `GitHubSyncService`, `RedisJsonCache`, `HybridRetriever`) and test doubles conform cleanly to their `Protocol` contracts.
- **Interface Segregation Principle (ISP)**:
  - `app/domain/ports.py` splits LLM capabilities into narrow ports (`EmbeddingPort`, `ResumeExtractorPort`, `PdfOcrPort`, `ChatStreamerPort`, `JDSynthesizerPort`) so consumers depend only on the methods they invoke.
- **Dependency Inversion Principle (DIP)**:
  - Services (`HealthCheckService`, `RagChatService`, `JDFitAnalyzerService`, `HybridRetriever`, `IngestionPipeline`, `DocumentService`, `PublicPortfolioService`) depend on `app/domain/ports.py` abstractions and injected repositories/session factories rather than concrete infrastructure drivers.

## 4. Design Patterns Introduced & Justifications

| Pattern | Location | Justification |
| --- | --- | --- |
| **Ports & Adapters** | `app/domain/ports.py`, `app/core/s3_client.py`, `app/services/gemini.py`, `app/services/cache.py` | Decouples business logic from S3, Gemini, GitHub, and Redis drivers while enabling lightweight unit testing. |
| **Repository** | `app/repositories/*.py` | Isolates SQLAlchemy ORM, `FOR UPDATE` locking, `pgvector` cosine search, and `tsvector` FTS SQL from controllers and domain orchestration. |
| **Strategy** | `app/services/chunking/` | Encapsulates distinct chunking algorithms (resume entities, insights, GitHub Markdown, PDF pages) behind `ChunkingStrategy`. |
| **Template Method** | `app/services/ingestion/pipeline.py` | Shares error capture, status transitions (`queued` -> `parsing` -> `indexed`/`failed`), tracing, and embedding across all background ingestion pipelines. |
| **Factory** | `app/services/ingestion/pipeline.py`, `app/services/ingestion/__init__.py`, `app/api/deps.py` | Centralizes pipeline and service construction with consistent dependency wiring. |
| **Facade** | `app/services/chunker.py`, `app/services/ingestion/__init__.py`, `app/services/chat.py`, `app/services/jd_analyzer.py`, `app/services/retrieval.py` | Preserves existing procedural entry points and test compatibility over refactored object-oriented internals. |

## 5. Before-and-After Module Dependency Improvements

- **Before**: `app/api/public.py` -> `app/api/candidate.py` -> `app/services/*` + `app/models/*` + `sqlalchemy`; `app/core/tracing.py` -> private `app/core/logging._scrub_string`; `app/main.py` -> `botocore`/`redis`/`sqlalchemy` exceptions.
- **After**:
  - `app/api/public.py` and `app/api/candidate.py` -> `app/api/deps.py` (peer-router dependency eliminated, verified via AST test in `tests/test_architecture_layers.py`).
  - `app/api/*` -> `app/services/*` -> `app/repositories/*` + `app/domain/*`.
  - `app/domain/` -> zero infrastructure dependencies (verified via AST test in `tests/test_architecture_layers.py`).
  - `app/core/tracing.py` -> public `app/core/logging.scrub_secrets`.

## 6. Important Classes & Responsibilities Refactored

- `HealthCheckService` (`app/services/health_service.py`): Extracted from `app/main.py` health route.
- `AuthService`, `CandidateService`, `DocumentService`, `PublicPortfolioService`: Extracted HTTP-independent use-case orchestration from `app/api/{internal,candidate,public}.py`.
- `RedisJsonCache` (`app/services/cache.py`) & `AnalyticsRecorder` (`app/services/analytics_logger.py`): Unified fail-open caching and analytics logging used by `RagChatService`, `JDFitAnalyzerService`, and `PublicPortfolioService`.
- `RagChatService` (`app/services/chat.py`), `JDFitAnalyzerService` (`app/services/jd_analyzer.py`), `HybridRetriever` (`app/services/retrieval.py`): Class-based services with explicit dependency injection and smaller single-purpose methods.
- `IngestionPipeline` & `IngestionPipelineFactory` (`app/services/ingestion/pipeline.py`): Separated from PDF/OCR processing, document lifecycle/cleanup, and error formatting.

## 7. Tests Executed & Actual Results

All tests and static checks were executed after the final code refactor:

- **Pytest Full Suite**: `.venv/bin/pytest` -> **62 passed** (54 pre-existing tests across 10 test modules + 8 new tests in `tests/test_architecture_layers.py`), 0 failed, 0 skipped.
- **Ruff Linter**: `.venv/bin/ruff check .` -> **All checks passed** (0 errors).
- **Ruff Formatter Check**: Verified formatted on all refactored/newly created files via `.venv/bin/ruff format`.
- **Application Import Smoke Check**: `.venv/bin/python -c "from app.main import app; print(app.title, len(app.routes))"` -> `ProofFolio API 8` (exited 0).

## 8. Remaining Technical Debt & Recommendations

1. **`app/core/tracing.py` (527 lines)**: Currently handles both Langfuse (v5 + v2 fallback) and OpenTelemetry span management in one module. A future refactor could split `LangfuseTracerAdapter` and `OtelTracerAdapter` behind a composite tracer interface if additional telemetry backends are added.
2. **Legacy File Formatting**: Pre-existing untouched files (such as `app/core/tracing.py`, `app/services/gemini.py`, and some older test files) were not reformatted wholesale to keep the refactoring diff focused and reviewable.
3. **Static Type Checking (`mypy` / `pyright`)**: Neither `mypy` nor `pyright` is currently installed in `.venv` or configured in `pyproject.toml`. Adding `mypy` or `pyright` to `[project.optional-dependencies].dev` is recommended to statically verify `Protocol` conformance in CI.
4. **Synchronous vs. Async Boundary in `RagChatService._retrieve_context`**: `RagChatService` uses `retrieve_fn` / `session_factory` hooks to preserve compatibility with `tests/test_error_handling.py` monkeypatches; once tests migrate to passing a `RetrieverPort` directly, `RagChatService` can drop `session_factory` completely.

## 9. Changes Not Completed & Why

- **Altering Existing Test Files' Monkeypatch Targets**: Existing test suites (`test_ingestion.py`, `test_resume_replacement.py`, `test_error_handling.py`, `test_chunker.py`, `test_observability.py`, `test_milestone2.py`, `test_milestone3.py`) monkeypatch module globals or override dependency functions imported from `app.api.candidate`. Per Rule 10 (preserve public APIs/contracts and avoid weakening tests), all existing tests were kept unmodified and backward-compatible facades/re-exports were maintained.
- **Database Schema / Migration Changes**: Zero schema or Alembic migration changes were made, preserving 100% database compatibility.
