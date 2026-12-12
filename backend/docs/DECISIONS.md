# Architectural Decisions Record (ADR)

## ADR-001: Segregated Python `Protocol` Ports over Abstract Base Classes for External Integrations

- **Problem**: High-level services (`ingestion`, `chat`, `jd_analyzer`, `retrieval`, `health_service`) were coupled directly to concrete `GeminiService`, `S3StorageService`, `GitHubSyncService`, and `aioredis.Redis` classes, and consumers requiring only embeddings or chat streaming depended on the entire `GeminiService` surface.
- **Decision**: Introduce `@runtime_checkable typing.Protocol` interfaces in `app/domain/ports.py` split by capability (`EmbeddingPort`, `ResumeExtractorPort`, `PdfOcrPort`, `ChatStreamerPort`, `JDSynthesizerPort`, `ObjectStoragePort`, `GitHubProviderPort`, `CachePort`, `RetrieverPort`).
- **Alternatives Considered**:
  1. Single monolithic `LLMClientABC` base class — rejected because it violates ISP and forces test doubles to implement unrelated methods.
  2. Keeping concrete class imports only — rejected because it maintains tight infrastructure coupling.
- **Trade-offs**: Structural subtyping provides zero-boilerplate conformance for existing classes and test fakes, though type checkers (`mypy`/`pyright`) should be run periodically to catch signature drift.

## ADR-002: Explicit Repository Layer for SQLAlchemy & pgvector Queries

- **Problem**: Route handlers in `app/api/candidate.py`, `app/api/public.py`, and `app/api/internal.py` contained raw `select`, `func.percentile_cont`, and `IntegrityError` handling, while `retrieval.py` and `ingestion.py` mixed orchestration with persistence SQL.
- **Decision**: Extract `CandidateRepository`, `DocumentRepository`, `CareerInsightRepository`, `AnalyticsRepository`, and `RetrievalRepository` under `app/repositories/`.
- **Alternatives Considered**: Moving SQL only into `app/services/` without repository classes — rejected because query projections, locking (`with_for_update`), and SQL aggregations would remain interleaved with business rules and LLM orchestration.
- **Trade-offs**: Adds a thin repository layer (~600 lines across 5 files) in exchange for isolated SQL, zero query duplication, and testable application services.

## ADR-003: Backward-Compatible Package/Module Facades During Decomposition

- **Problem**: Existing integration tests, unit tests, and `evals/` scripts import symbols from `app.services.chunker`, `app.services.ingestion`, `app.services.chat`, `app.services.retrieval`, and `app.api.candidate` (including FastAPI `dependency_overrides` and `monkeypatch.setattr` targets).
- **Decision**: Decompose `chunker` (`app/services/chunking/*` + `app/services/chunker.py`) and `ingestion` (`app/services/ingestion/*` package) behind stable public facades, and re-export `get_s3_service`, `get_gemini_service`, `get_github_service` from `app/api/deps.py` into `app/api/candidate.py`.
- **Alternatives Considered**: Updating all test files and `evals/` to point directly to internal submodules — rejected per Rule 10 (preserve existing public APIs/contracts and minimize blast radius).
- **Trade-offs**: Preserves 100% compatibility with all 54 baseline tests and `evals/` scripts while allowing new code to inject dependencies cleanly.

## ADR-004: Centralized Fail-Open `RedisJsonCache` and `AnalyticsRecorder`

- **Problem**: `chat.py` and `jd_analyzer.py` duplicated Redis `get`/`set` JSON error handling, SHA-256 versioned cache key hashing, and `AsyncSessionLocal` `AnalyticsEvent` insertion with `SQLAlchemyError` swallowing; `public.py` also duplicated profile-view analytics persistence.
- **Decision**: Extract `app/services/cache.py` (`RedisJsonCache`, `build_versioned_cache_key`) and `app/services/analytics_logger.py` (`AnalyticsRecorder`).
- **Alternatives Considered**: A generic decorator over functions — rejected because chat streaming yields SSE chunks incrementally and needs explicit cache hit/miss control over `citations`, `token`, and `done` frames.
- **Trade-offs**: Keeps cache-key schemas explicit while eliminating duplicated error-handling and serialization code.

## ADR-005: Declarative Model Pricing Lookup in `llm_telemetry.py`

- **Problem**: `estimate_cost_breakdown_usd` used an `if/elif/else` chain comparing model names to settings.
- **Decision**: Replace the conditional chain with `_build_pricing_table()` mapping configured model names to `(input_rate, output_rate)` tuples with a clean default fallback.
- **Trade-offs**: Easy to extend for additional Gemini models without branching logic.
