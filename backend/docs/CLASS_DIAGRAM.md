# Class & Interface Diagrams

## Domain Ports & Infrastructure Adapters

```mermaid
classDiagram
    class ObjectStoragePort {
        <<Protocol>>
        +check_bucket_access() bool
        +upload_bytes(key, data, content_type) str
        +download_bytes(key) bytes
        +delete_object(key) None
        +generate_presigned_download_url(key, expires_in) str
    }

    class EmbeddingPort {
        <<Protocol>>
        +embed_texts(items) list~list~float~~
        +embed_query(query) list~float~
    }

    class ChatStreamerPort {
        <<Protocol>>
        +stream_grounded_chat(system_prompt, user_prompt) AsyncIterator~str~
    }

    class JDSynthesizerPort {
        <<Protocol>>
        +extract_jd_requirements(job_description) JDRequirementsExtraction
        +synthesize_jd_fit(system_prompt, evidence_prompt) JDFitResponse
    }

    class GitHubProviderPort {
        <<Protocol>>
        +list_repos(access_token) list~GitHubRepoItem~
        +get_repo_head(access_token, repo_full_name) tuple
        +fetch_repo_markdown_bundle(access_token, repo_full_name) GitHubRepoBundle
    }

    class CachePort {
        <<Protocol>>
        +get_json(key) Any
        +set_json(key, value, ttl_seconds) None
    }

    class S3StorageService
    class GeminiService
    class GitHubSyncService
    class RedisJsonCache

    ObjectStoragePort <|.. S3StorageService
    EmbeddingPort <|.. GeminiService
    ChatStreamerPort <|.. GeminiService
    JDSynthesizerPort <|.. GeminiService
    GitHubProviderPort <|.. GitHubSyncService
    CachePort <|.. RedisJsonCache
```

## Ingestion Template Method & Chunking Strategy Hierarchies

```mermaid
classDiagram
    class IngestionPipeline {
        <<abstract>>
        +run() None
        #_execute_steps() tuple
        #_build_trace_input()* dict
        #_prepare_chunks()* PreparedIngestionData
        #_persist_results(prepared, vectors) None
        #_prepare_transaction(session, prepared) list~str~
        #_after_persist_commit(stale_keys) None
    }

    class ResumeIngestionPipeline
    class SupportingPdfIngestionPipeline
    class GitHubRepoIngestionPipeline
    class IngestionPipelineFactory {
        +create_resume_pipeline() ResumeIngestionPipeline
        +create_supporting_pdf_pipeline() SupportingPdfIngestionPipeline
        +create_github_repo_pipeline() GitHubRepoIngestionPipeline
    }

    IngestionPipeline <|-- ResumeIngestionPipeline
    IngestionPipeline <|-- SupportingPdfIngestionPipeline
    IngestionPipeline <|-- GitHubRepoIngestionPipeline
    IngestionPipelineFactory ..> ResumeIngestionPipeline : creates
    IngestionPipelineFactory ..> SupportingPdfIngestionPipeline : creates
    IngestionPipelineFactory ..> GitHubRepoIngestionPipeline : creates

    class ChunkingStrategy {
        <<abstract>>
        +chunk()* list~ChunkPayload~
        #_build_payload() ChunkPayload
    }

    class ResumeChunkingStrategy
    class CareerInsightChunkingStrategy
    class GitHubMarkdownChunkingStrategy
    class PdfPagesChunkingStrategy

    ChunkingStrategy <|-- ResumeChunkingStrategy
    ChunkingStrategy <|-- CareerInsightChunkingStrategy
    ChunkingStrategy <|-- GitHubMarkdownChunkingStrategy
    ChunkingStrategy <|-- PdfPagesChunkingStrategy
```

## Application Services & Repositories

```mermaid
classDiagram
    class CandidateService {
        +get_me(candidate_id) CandidateMeResponse
        +update_profile(candidate_id, payload) CandidateMeResponse
        +get_analytics(candidate_id) CandidateAnalyticsResponse
    }

    class DocumentService {
        +queue_resume_upload(...) tuple
        +queue_supporting_pdf_upload(...) tuple
        +list_documents(candidate_id) list~DocumentResponse~
        +delete_document(candidate_id, document_id, s3) None
        +list_github_repos(...) list~GitHubRepoItem~
        +prepare_github_repo_sync(...) tuple
        +create_insight(...) CareerInsightResponse
        +delete_insight(...) None
    }

    class PublicPortfolioService {
        +get_published_candidate(slug) Candidate
        +get_public_portfolio(slug, s3) PublicPortfolioResponse
    }

    class RagChatService {
        +stream_events(...) AsyncIterator~str~
    }

    class JDFitAnalyzerService {
        +analyze(...) JDFitResponse
    }

    class CandidateRepository
    class DocumentRepository
    class CareerInsightRepository
    class AnalyticsRepository
    class RetrievalRepository

    CandidateService --> CandidateRepository
    CandidateService --> DocumentRepository
    CandidateService --> AnalyticsRepository
    DocumentService --> CandidateRepository
    DocumentService --> DocumentRepository
    DocumentService --> CareerInsightRepository
    PublicPortfolioService --> CandidateRepository
    PublicPortfolioService --> DocumentRepository
    PublicPortfolioService --> AnalyticsRepository
    RagChatService --> CachePort
    RagChatService --> ChatStreamerPort
    JDFitAnalyzerService --> JDSynthesizerPort
    HybridRetriever --> RetrievalRepository
    HybridRetriever --> EmbeddingPort
```
