# ProofFolio AWS Production Observability Guide

This guide maps ProofFolio's local Docker observability stack (`structlog`, Prometheus `/metrics`, OpenTelemetry, and Langfuse) directly to AWS production services with zero application code changes.

---

## 1. Architecture Mapping (Local -> AWS)

| Pillar | Local Compose (`observability` profile) | AWS Production Equivalent | Configuration Switch |
| :--- | :--- | :--- | :--- |
| **Structured Logs** | Docker `stdout` (`LOG_FORMAT=json`) | **Amazon CloudWatch Logs** (via ECS `awslogs` log driver) | Keep `LOG_FORMAT=json`, `LOG_LEVEL=INFO` |
| **Metrics Scrape** | Prometheus (`prom/prometheus:latest`) scraping `backend:8000/metrics` | **Amazon Managed Service for Prometheus (AMP)** via **ADOT Collector** (`aws-otel-collector` sidecar) | Set `METRICS_BEARER_TOKEN` in Secrets Manager + configure ADOT Prometheus receiver |
| **Dashboards & Alerts** | Grafana OSS (`grafana/grafana-oss:latest`) | **Amazon Managed Grafana (AMG)** connected to AMP & CloudWatch Logs | Import `observability/grafana/provisioning/dashboards/prooffolio-ai-ops.json` |
| **Distributed Traces** | Optional OTLP HTTP collector | **AWS X-Ray** via ADOT Collector (`OTEL_EXPORTER_OTLP_ENDPOINT`) | Set `OTEL_ENABLED=true` and `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318/v1/traces` |
| **LLM Evaluation & RAG Traces** | Langfuse SDK (no-op when disabled) | **Langfuse Cloud** or self-hosted ECS Langfuse | Set `LANGFUSE_ENABLED=true`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` |

---

## 2. ECS Task Definition & Sidecar Wiring

1. **Application Container (`prooffolio-backend`):**
   - Configure ECS `logConfiguration` with `logDriver: awslogs` pointing to `/ecs/prooffolio/backend`.
   - Inject `METRICS_BEARER_TOKEN`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY` from **AWS Secrets Manager** (never bake keys into container images).
   - Set environment variables:
     - `LOG_FORMAT=json`
     - `METRICS_ENABLED=true`
     - `OTEL_ENABLED=true`
     - `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318/v1/traces`

2. **ADOT Collector Sidecar (`public.ecr.aws/aws-observability/aws-otel-collector`):**
   - **Prometheus Receiver:** Scrapes `http://127.0.0.1:8000/metrics` every 15s using the injected `METRICS_BEARER_TOKEN` header and remote-writes via SigV4 to the **Amazon Managed Prometheus** workspace endpoint.
   - **OTLP Receiver:** Accepts OTLP/HTTP spans on port `4318` from `TelemetryTracer` and exports to **AWS X-Ray**.

3. **Security Hardening for `/metrics`:**
   - Do **not** expose `/metrics` publicly through the Application Load Balancer (ALB) listener rules, or block external paths matching `/metrics` in AWS WAF.
   - Keep `METRICS_BEARER_TOKEN` non-empty in production so even internal VPC callers must present `Authorization: Bearer <METRICS_BEARER_TOKEN>`.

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

### Track Gemini Spend & Token Volume by Operation
Prometheus/AMP PromQL equivalent from `prooffolio_llm_estimated_cost_usd_total` and `prooffolio_llm_tokens_total`:
```promql
sum(increase(prooffolio_llm_estimated_cost_usd_total[24h])) by (model, operation)
```

---

## 4. Importing Dashboards & Alerts into AWS

1. **Amazon Managed Grafana:** Upload `observability/grafana/provisioning/dashboards/prooffolio-ai-ops.json` via Grafana UI -> Dashboards -> Import and map the `prooffolio-prometheus` datasource variable to your AMP datasource.
2. **Amazon Managed Prometheus Rule Manager:** Load `observability/prometheus/alerts.yml` into your AMP workspace rule groups and route `critical`/`warning` alerts via **Amazon SNS** to Slack/PagerDuty.
