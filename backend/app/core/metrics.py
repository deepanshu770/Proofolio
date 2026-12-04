from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.core.config import get_settings

HTTP_REQUESTS_TOTAL = Counter(
    "prooffolio_http_requests_total",
    "Total HTTP requests served by ProofFolio API.",
    ["method", "route", "status_code"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "prooffolio_http_request_duration_seconds",
    "HTTP request duration in seconds.",
    ["method", "route"],
    buckets=[0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0],
)

RATE_LIMIT_HITS_TOTAL = Counter(
    "prooffolio_rate_limit_hits_total",
    "Total public endpoint rate-limit rejections.",
    ["endpoint_group"],
)

RAG_TTFT_SECONDS = Histogram(
    "prooffolio_rag_ttft_seconds",
    "Streaming Time to First Token (TTFT) in seconds.",
    ["scope", "cache_hit"],
    buckets=[0.05, 0.1, 0.25, 0.5, 1.0, 1.5, 2.5, 5.0, 10.0],
)

RAG_RETRIEVAL_DURATION_SECONDS = Histogram(
    "prooffolio_rag_retrieval_duration_seconds",
    "Latency of Hybrid RAG retrieval stages in seconds.",
    ["stage"],
)

RAG_TOP_COSINE_SIMILARITY = Histogram(
    "prooffolio_rag_top_cosine_similarity",
    "Distribution of highest vector cosine similarity per query.",
    ["scope"],
    buckets=[0.1, 0.2, 0.3, 0.38, 0.5, 0.65, 0.8, 0.9, 1.0],
)

RAG_CACHE_EVENTS_TOTAL = Counter(
    "prooffolio_rag_cache_events_total",
    "Redis semantic cache lookup outcomes.",
    ["result"],
)

RAG_REFUSALS_TOTAL = Counter(
    "prooffolio_rag_refusals_total",
    "Grounded refusal counts by refusal reason.",
    ["reason"],
)

LLM_TOKENS_TOTAL = Counter(
    "prooffolio_llm_tokens_total",
    "Gemini API token usage by model, operation, and token direction.",
    ["model", "operation", "token_type"],
)

LLM_ESTIMATED_COST_USD_TOTAL = Counter(
    "prooffolio_llm_estimated_cost_usd_total",
    "Estimated Gemini API spend in USD.",
    ["model", "operation"],
)

LLM_ERRORS_TOTAL = Counter(
    "prooffolio_llm_errors_total",
    "Categorized Gemini API errors.",
    ["model", "operation", "error_type"],
)

INGESTION_JOBS_TOTAL = Counter(
    "prooffolio_ingestion_jobs_total",
    "Document ingestion outcomes by source type and status.",
    ["source_type", "status"],
)

INGESTION_DURATION_SECONDS = Histogram(
    "prooffolio_ingestion_duration_seconds",
    "End-to-end document ingestion duration in seconds.",
    ["source_type"],
)

PROMPT_INJECTION_FLAGS_TOTAL = Counter(
    "prooffolio_prompt_injection_flags_total",
    "Prompt-injection detections during sanitization.",
    ["source_type", "severity"],
)


def estimate_cost_breakdown_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, float]:
    """Estimate input, output, and total USD cost from configured per-1M token rates."""
    settings = get_settings()
    if model == settings.GEMINI_EMBEDDING_MODEL:
        in_rate = settings.GEMINI_EMBEDDING_COST_PER_1M
        out_rate = 0.0
    elif model == settings.GEMINI_FAST_MODEL:
        in_rate = settings.GEMINI_FAST_INPUT_COST_PER_1M
        out_rate = settings.GEMINI_FAST_OUTPUT_COST_PER_1M
    else:
        in_rate = settings.GEMINI_MAIN_INPUT_COST_PER_1M
        out_rate = settings.GEMINI_MAIN_OUTPUT_COST_PER_1M

    in_cost = (max(0, input_tokens) / 1_000_000.0) * in_rate
    out_cost = (max(0, output_tokens) / 1_000_000.0) * out_rate
    return {
        "input": round(in_cost, 8),
        "output": round(out_cost, 8),
        "total": round(in_cost + out_cost, 8),
    }


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Estimate total Gemini USD cost using settings-configured per-1M token pricing."""
    return estimate_cost_breakdown_usd(model, input_tokens, output_tokens)["total"]


def record_http_request(method: str, route: str, status_code: int, duration_seconds: float) -> None:
    HTTP_REQUESTS_TOTAL.labels(
        method=method.upper(),
        route=route,
        status_code=str(status_code),
    ).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(
        method=method.upper(),
        route=route,
    ).observe(max(0.0, duration_seconds))


def record_rate_limit_hit(action: str) -> None:
    endpoint_group = {
        "public_chat": "chat",
        "chat": "chat",
        "public_jd_fit": "jd_fit",
        "jd_fit": "jd_fit",
    }.get(action, "other")
    RATE_LIMIT_HITS_TOTAL.labels(endpoint_group=endpoint_group).inc()


def record_rag_ttft(scope: str, cache_hit: bool, seconds: float) -> None:
    RAG_TTFT_SECONDS.labels(
        scope=scope,
        cache_hit="true" if cache_hit else "false",
    ).observe(max(0.0, seconds))


def record_retrieval_stage(stage: str, seconds: float) -> None:
    RAG_RETRIEVAL_DURATION_SECONDS.labels(stage=stage).observe(max(0.0, seconds))


def record_top_cosine(scope: str, cosine: float) -> None:
    clamped = max(0.0, min(1.0, float(cosine)))
    RAG_TOP_COSINE_SIMILARITY.labels(scope=scope).observe(clamped)


def record_cache_event(hit: bool) -> None:
    RAG_CACHE_EVENTS_TOTAL.labels(result="hit" if hit else "miss").inc()


def record_refusal(reason: str) -> None:
    normalized = reason if reason in {"below_threshold", "no_chunks", "model_refusal"} else "model_refusal"
    RAG_REFUSALS_TOTAL.labels(reason=normalized).inc()


def record_llm_usage(
    model: str,
    operation: str,
    input_tokens: int,
    output_tokens: int,
) -> float:
    safe_in = max(0, int(input_tokens))
    safe_out = max(0, int(output_tokens))
    if safe_in:
        LLM_TOKENS_TOTAL.labels(model=model, operation=operation, token_type="input").inc(safe_in)
    if safe_out:
        LLM_TOKENS_TOTAL.labels(model=model, operation=operation, token_type="output").inc(safe_out)

    cost = estimate_cost_usd(model, safe_in, safe_out)
    if cost > 0:
        LLM_ESTIMATED_COST_USD_TOTAL.labels(model=model, operation=operation).inc(cost)
    return cost


def record_llm_error(model: str, operation: str, error_type: str) -> None:
    normalized = (
        error_type
        if error_type in {"rate_limit", "timeout", "schema_error", "api_error"}
        else "api_error"
    )
    LLM_ERRORS_TOTAL.labels(model=model, operation=operation, error_type=normalized).inc()


def record_ingestion_job(source_type: str, status: str, duration_seconds: float) -> None:
    normalized_status = "indexed" if status == "indexed" else "failed"
    INGESTION_JOBS_TOTAL.labels(source_type=source_type, status=normalized_status).inc()
    INGESTION_DURATION_SECONDS.labels(source_type=source_type).observe(max(0.0, duration_seconds))


def record_prompt_injection(source_type: str, severity: str, count: int = 1) -> None:
    normalized_sev = severity if severity in {"medium", "high"} else "medium"
    PROMPT_INJECTION_FLAGS_TOTAL.labels(
        source_type=source_type or "unknown",
        severity=normalized_sev,
    ).inc(max(1, int(count)))


def render_prometheus_metrics() -> tuple[bytes, str]:
    """Serialize all metrics in Prometheus exposition format."""
    return generate_latest(), CONTENT_TYPE_LATEST
