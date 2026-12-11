# ProofFolio AWS Production Observability Guide

This guide maps ProofFolio's observability stack (`structlog`, OpenTelemetry, and Langfuse) directly to AWS production services with zero application code changes.

---

## 1. Architecture Mapping (Local -> AWS)

| Pillar | Local Compose | AWS Production Equivalent | Configuration Switch |
| :--- | :--- | :--- | :--- |
| **Structured Logs** | Docker `stdout` (`LOG_FORMAT=json`) | **Amazon CloudWatch Logs** (via ECS `awslogs` log driver) | Keep `LOG_FORMAT=json`, `LOG_LEVEL=INFO` |
| **Distributed Traces** | Optional OTLP HTTP collector | **AWS X-Ray** via ADOT Collector (`OTEL_EXPORTER_OTLP_ENDPOINT`) | Set `OTEL_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318/v1/traces` |
| **LLM Evaluation & RAG Traces** | Langfuse SDK (no-op when disabled) | **Langfuse Cloud** or self-hosted ECS Langfuse | Set `LANGFUSE_ENABLED=true`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` |

---

## 2. ECS Task Definition & Sidecar Wiring

1. **Application Container (`prooffolio-backend`):**
   - Configure ECS `logConfiguration` with `logDriver: awslogs` pointing to `/ecs/prooffolio/backend`.
   - Inject `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` from **AWS Secrets Manager** (never bake keys into container images).
   - Set environment variables:
     - `LOG_FORMAT=json`
     - `OTEL_ENABLED=true`
     - `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318/v1/traces`

2. **ADOT Collector Sidecar (`public.ecr.aws/aws-observability/aws-otel-collector`):**
   - **OTLP Receiver:** Accepts OTLP/HTTP spans on port `4318` from `TelemetryTracer` and exports to **AWS X-Ray**.

---

## 3. Useful CloudWatch Logs Insights Queries

Because every backend and background ingestion log line is emitted as single-line JSON with `request_id`, `route`, and `candidate_id`, you can trace failures immediately in CloudWatch Logs Insights:

### Correlate an end-to-end request across HTTP + Background Ingestion
```sql
fields @timestamp, event, level, route, status_code, latency_ms, candidate_id, document_id
| filter request_id = "REPLACE_WITH_X_REQUEST_ID"
| sort @timestamp asc
```

### Find Slow RAG Queries or Streaming Errors
```sql
fields @timestamp, request_id, route, status_code, latency_ms, candidate_id, error
| filter event = "http_request_completed" and (status_code >= 500 or latency_ms > 3000)
| sort @timestamp desc
| limit 50
```

### Audit Grounded Refusals & Prompt-Injection Detections
```sql
fields @timestamp, event, request_id, candidate_id, source_type, refusal_reason, matched_categories
| filter event in ["rag_chat_refused", "prompt_injection_detected"]
| sort @timestamp desc
| limit 100
```
