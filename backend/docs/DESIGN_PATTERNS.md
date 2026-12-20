# Design Patterns

This document describes the design patterns implemented in the ProofFolio backend, why each pattern was chosen, and where it lives.

## 1. Ports and Adapters (Hexagonal Boundaries + Dependency Inversion)

- **Location**: `app/domain/ports.py`, implemented by `app/core/s3_client.py` (`S3StorageService`), `app/services/gemini.py` (`GeminiService`), `app/services/github_sync.py` (`GitHubSyncService`), `app/services/cache.py` (`RedisJsonCache`), `app/services/retrieval.py` (`HybridRetriever`).
- **Why**: Previously, routers and business pipelines depended directly on concrete SDK wrappers (`GeminiService`, `S3StorageService`, raw `aioredis.Redis`). By introducing segregated `@runtime_checkable Protocol` interfaces (`EmbeddingPort`, `ChatStreamerPort`, `JDSynthesizerPort`, `PdfOcrPort`, `ResumeExtractorPort`, `ObjectStoragePort`, `CachePort`, `GitHubProviderPort`, `RetrieverPort`), consumers depend only on the narrow methods they require (ISP + DIP).
- **Maintainability Impact**: Simplifies unit testing with plain Python test doubles and allows swapping storage, cache, or LLM providers without modifying orchestration logic.

## 2. Repository Pattern

- **Location**: `app/repositories/` (`CandidateRepository`, `DocumentRepository`, `CareerInsightRepository`, `AnalyticsRepository`, `RetrievalRepository`).
- **Why**: SQLAlchemy `select`, `delete`, `update`, `percentile_cont`, and raw `pgvector`/`tsvector` SQL were previously scattered across `app/api/candidate.py`, `app/api/public.py`, `app/api/internal.py`, `app/services/dev_auth.py`, `app/services/retrieval.py`, and `app/services/ingestion.py`.
- **Maintainability Impact**: Centralizes tenant-scoped queries, eliminates duplicated projection SQL (e.g., `_CHUNK_PROJECTION` in `RetrievalRepository`), and keeps HTTP controllers free of ORM details.

## 3. Strategy Pattern

- **Location**: `app/services/chunking/base.py` (`ChunkingStrategy` ABC) and `app/services/chunking/strategies.py` (`ResumeChunkingStrategy`, `CareerInsightChunkingStrategy`, `GitHubMarkdownChunkingStrategy`, `PdfPagesChunkingStrategy`).
- **Why**: Each source document type has fundamentally different structural boundaries (entity-level resume blocks + fallback page coverage, Q&A insight pairs, heading-scoped code-fence-safe Markdown, and page-preserving PDF windows).
- **Maintainability Impact**: New document types can be supported by adding a new `ChunkingStrategy` subclass without modifying existing strategies (OCP).

## 4. Template Method Pattern

- **Location**: `app/services/ingestion/pipeline.py` (`IngestionPipeline` ABC with `ResumeIngestionPipeline`, `SupportingPdfIngestionPipeline`, `GitHubRepoIngestionPipeline`).
- **Why**: All background document ingestion jobs share an identical lifecycle: bind request context -> open trace -> mark `'parsing'` -> prepare chunks -> embed chunks -> run DB transaction + mark `'indexed'` -> cleanup -> catch/classify errors -> mark `'failed'` -> flush tracer. Only preparation, validation, pre-commit transaction hooks, document metadata, and post-commit cleanup differ.
- **Maintainability Impact**: Prevents divergence in error handling, tracing, and status transitions across pipelines.

## 5. Factory Pattern

- **Location**: `app/services/ingestion/pipeline.py` and `app/services/ingestion/__init__.py` (`IngestionPipelineFactory`), plus FastAPI dependency factories in `app/api/deps.py`.
- **Why**: Centralizes pipeline instantiation with shared `session_factory` and `token_decryptor` wiring so callers do not duplicate construction parameters.

## 6. Adapter & Fail-Open Wrapper Pattern

- **Location**: `app/services/cache.py` (`RedisJsonCache`), `app/services/analytics_logger.py` (`AnalyticsRecorder`), `app/core/s3_client.py` (`S3StorageService`), `app/core/tracing.py` (`TelemetryTracer` / `TraceObservationHandle`).
- **Why**: Infrastructure failures in non-critical paths (Redis cache read/write, analytics logging, Langfuse/OTel span export) must never fail recruiter chat or JD fit requests. Wrapping driver calls in dedicated adapters isolates `RedisError`, `SQLAlchemyError`, and SDK version differences (Langfuse v5 vs v2) in one place.

## 7. Facade Pattern

- **Location**: `app/services/chunker.py`, `app/services/ingestion/__init__.py`, `app/services/chat.py` (`stream_rag_chat_events`), `app/services/jd_analyzer.py` (`analyze_job_description`), `app/services/retrieval.py` (`hybrid_retrieve`).
- **Why**: Preserves simple procedural entry points and backward-compatible imports while delegating internally to object-oriented services (`RagChatService`, `JDFitAnalyzerService`, `HybridRetriever`) and modular subpackages.
