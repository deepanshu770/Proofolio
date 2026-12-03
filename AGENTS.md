# Workspace Engineering Rules (Antigravity)

You are building **ProofFolio**, a multi-tenant AI portfolio platform and citation-grounded RAG evidence engine. Every file you write must conform to `docs/MASTER_SPEC.md`.

## Non-Negotiable Technical Invariants

1. **Gemini SDK & Models (2026 Standard):**
   - ALWAYS use `google-genai` (`from google import genai` and `from google.genai import types`). NEVER install or import the legacy `google-generativeai` package.
   - NEVER hardcode model strings in business logic. Load them from settings (`GEMINI_MAIN_MODEL=gemini-3.8-flash`, `GEMINI_FAST_MODEL=gemini-3.5-flash-lite`, `GEMINI_EMBEDDING_MODEL=gemini-embedding-2`, `EMBEDDING_DIMENSIONS=768`).
   - **CRITICAL `gemini-embedding-2` Rule:** Passing a list of strings to `client.models.embed_content(model="gemini-embedding-2", contents=[...])` returns ONE aggregated embedding, NOT per-item embeddings. Always embed each chunk individually (using `asyncio.Semaphore(8)` for concurrency) with `types.EmbedContentConfig(output_dimensionality=768)`. Prefix text-only documents with `title: {title} | text: {content}` and text-only queries with `task: search result | query: {query}`.

2. **Strict Multi-Tenant Data Isolation:**
   - Every SQL query touching `documents`, `chunks`, `career_insights`, `chat_sessions`, or `analytics_events` MUST explicitly filter by `candidate_id`.
   - Zero cross-candidate leakage is tolerated. Write automated unit tests proving Tenant A cannot retrieve Tenant B's chunks.

3. **Zero-Hallucination & Security Guardrails:**
   - Every factual statement generated in Recruiter RAG Chat or JD Fit Analyzer MUST cite valid `chunk_id` values returned from retrieval.
   - Never fabricate citations, skills, or dates. If retrieval returns no relevant evidence (below threshold or empty), return a clear refusal stating no verified evidence exists.
   - All ingested PDF text and GitHub Markdown MUST pass through the prompt-injection sanitizer before chunking/embedding.

4. **Auth & Secret Hygiene:**
   - Use Auth.js v5 (`next-auth@beta`) with root `auth.ts` and `app/api/auth/[...nextauth]/route.ts`. Never use legacy `pages/api/auth` patterns.
   - GitHub OAuth access tokens MUST be encrypted at rest using Fernet (`GITHUB_TOKEN_ENCRYPTION_KEY`) in PostgreSQL and NEVER exposed to the browser client.

5. **Local-to-AWS Cloud Portability:**
   - Use `boto3` S3 client for all PDF file storage. Local development points `S3_ENDPOINT_URL` to MinIO (`http://minio:9000`); AWS deployment leaves `S3_ENDPOINT_URL` empty to use native AWS S3 + IAM roles. Never write uploaded files permanently to local container disk.

6. **Execution Discipline:**
   - No placeholder `TODO` stubs, fake mock responses in production routes, or skipped tests.
   - Complete ONLY the active milestone's scope. Run every verification command listed in the prompt's gate and fix all errors before concluding your turn.