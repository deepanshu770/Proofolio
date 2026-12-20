# Dependency Flow & Execution Flows

## Layered Dependency Direction

```mermaid
flowchart TD
    API["API Layer (internal, candidate, public, deps, middleware)"] --> Services["Services Layer (auth, candidate, document, public_portfolio, chat, jd_analyzer, ingestion, chunking)"]
    Services --> Domain["Domain Layer (ports.py, models.py)"]
    Services --> Repos["Repository Layer (candidate, document, career_insight, analytics, retrieval)"]
    Services --> Core["Core Infrastructure (config, database, s3_client, redis_client, security, logging, tracing)"]
    Repos --> Models["ORM Models (Candidate, Document, Chunk, CareerInsight, AnalyticsEvent)"]
    Repos --> Domain
    API --> Schemas["Pydantic Schemas"]
    Services --> Schemas
```

Key boundaries:
- `app/api/public.py` and `app/api/candidate.py` share dependencies solely through `app/api/deps.py` (no peer-router coupling).
- `app/domain/` has zero imports of `sqlalchemy`, `fastapi`, `boto3`, `redis`, or `google.genai`.
- `app/repositories/` isolates all SQLAlchemy ORM and raw `pgvector`/`tsvector` SQL queries.

## Recruiter Hybrid RAG Chat Flow (`POST /api/public/u/{slug}/chat`)

```mermaid
sequenceDiagram
    participant Client as Recruiter Client
    participant Router as "public.py"
    participant PortfolioSvc as "PublicPortfolioService"
    participant ChatSvc as "RagChatService"
    participant Cache as "RedisJsonCache"
    participant Retriever as "HybridRetriever"
    participant LLM as "GeminiService"
    participant Analytics as "AnalyticsRecorder"

    Client->>Router: "POST /api/public/u/{slug}/chat"
    Router->>PortfolioSvc: "get_published_candidate(slug)"
    PortfolioSvc-->>Router: Candidate (id, index_version)
    Router->>ChatSvc: "stream_events(candidate_id, index_version, query, scope)"
    ChatSvc->>Cache: "get_json(cache_key)"
    alt Cache Hit
        Cache-->>ChatSvc: Cached citations & answer
        ChatSvc-->>Client: "SSE citations + token + done"
    else Cache Miss
        ChatSvc->>Retriever: "retrieve(candidate_id, query, scope)"
        Retriever->>LLM: "embed_query(query)"
        Retriever-->>ChatSvc: Top RRF-ranked chunks
        ChatSvc-->>Client: "SSE citations"
        ChatSvc->>LLM: "stream_grounded_chat(system, prompt)"
        loop Token Deltas
            LLM-->>ChatSvc: raw_delta
            ChatSvc-->>Client: "SSE token (filtered [C#])"
        end
        ChatSvc->>Cache: "set_json(cache_key, payload, 24h)"
        ChatSvc->>Analytics: "record(chat_query / chat_refusal)"
        ChatSvc-->>Client: "SSE done"
    end
```

## Background Resume Replacement Flow (`POST /api/candidate/documents/resume`)

```mermaid
sequenceDiagram
    participant Candidate as Candidate Client
    participant Router as "candidate.py"
    participant DocSvc as "DocumentService"
    participant S3 as "ObjectStoragePort"
    participant Repo as "DocumentRepository / CandidateRepository"
    participant Pipeline as "ResumeIngestionPipeline"

    Candidate->>Router: "POST /api/candidate/documents/resume"
    Router->>DocSvc: "queue_resume_upload(...)"
    DocSvc->>S3: "upload_bytes(new_s3_key)"
    DocSvc->>Repo: "lock_for_update + assert_no_active_resume_parse + insert queued Document"
    alt DB Queue Fails
        DocSvc->>S3: "delete_object(new_s3_key)"
    end
    DocSvc-->>Router: "DocumentQueuedResponse (202)"
    Router-->>Candidate: "202 Accepted"
    Pipeline->>Repo: "mark status = parsing"
    Pipeline->>S3: "download_bytes(new_s3_key)"
    Pipeline->>Pipeline: "parse_pdf + sanitize_pages + extract_resume_schema + chunk_resume + embed_texts"
    Pipeline->>Repo: "lock candidate + delete old resume rows/chunks + update profile_json + index chunks + bump index_version"
    Pipeline->>S3: "delete superseded S3 keys (post-commit)"
```
