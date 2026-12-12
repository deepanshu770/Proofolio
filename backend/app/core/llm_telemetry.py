"""Dedicated telemetry helpers separating LLM cost accounting and tracing from business logic."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.tracing import TelemetryTracer, TraceObservationHandle, get_tracer


def _build_pricing_table() -> dict[str, tuple[float, float]]:
    """Build a model-name -> `(input_cost_per_1m, output_cost_per_1m)` lookup table."""
    settings = get_settings()
    return {
        settings.GEMINI_EMBEDDING_MODEL: (settings.GEMINI_EMBEDDING_COST_PER_1M, 0.0),
        settings.GEMINI_FAST_MODEL: (
            settings.GEMINI_FAST_INPUT_COST_PER_1M,
            settings.GEMINI_FAST_OUTPUT_COST_PER_1M,
        ),
        settings.GEMINI_MAIN_MODEL: (
            settings.GEMINI_MAIN_INPUT_COST_PER_1M,
            settings.GEMINI_MAIN_OUTPUT_COST_PER_1M,
        ),
    }


def estimate_cost_breakdown_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
) -> dict[str, float]:
    """Estimate input, output, and total USD cost from configured per-1M token rates."""
    settings = get_settings()
    pricing_table = _build_pricing_table()
    default_rates = (
        settings.GEMINI_MAIN_INPUT_COST_PER_1M,
        settings.GEMINI_MAIN_OUTPUT_COST_PER_1M,
    )
    in_rate, out_rate = pricing_table.get(model, default_rates)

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


def extract_usage_tokens(obj: Any) -> tuple[int, int]:
    """Extract `(prompt_tokens, output_tokens)` from a Gemini response or stream chunk."""
    usage = getattr(obj, "usage_metadata", None)
    if usage is None:
        return 0, 0
    return (
        int(getattr(usage, "prompt_token_count", 0) or 0),
        int(getattr(usage, "candidates_token_count", 0) or 0),
    )


def fallback_token_count(char_count: int) -> int:
    """Estimate token count (~4 chars/token) when the provider omits usage metadata."""
    return max(1, char_count // 4)


class LLMGenerationObserver:
    """Telemetry recorder bound to an active Langfuse/OTel generation observation."""

    def __init__(self, handle: TraceObservationHandle) -> None:
        """Bind a trace observation handle."""
        self._handle = handle
        self.failure_recorded = False
        self._stream_model: str | None = None
        self._stream_in_tokens = 0
        self._stream_out_tokens = 0
        self._stream_parts: list[str] = []
        self._first_token_at: datetime | None = None

    def record_error(self, model_name: str, exc: Exception, error_type: str | None = None) -> None:
        """Record the failing model name on the active attempt."""
        self._stream_model = model_name

    def mark_failed(self, exc: Exception, *, model: str | None = None) -> None:
        """Mark the generation observation as errored without interrupting control flow."""
        if self.failure_recorded:
            return
        self.failure_recorded = True
        self._handle.update(
            model=model or self._stream_model,
            level="ERROR",
            status_message=str(exc),
        )

    def record_success(
        self,
        model_name: str,
        *,
        response: Any = None,
        output: Any = None,
        fallback_input_chars: int = 0,
        default_input_tokens: int | None = None,
    ) -> tuple[int, int]:
        """Record token usage, USD cost, and observation output for a non-streaming call."""
        in_tok, out_tok = extract_usage_tokens(response)
        if in_tok == 0 and out_tok == 0:
            in_tok = (
                default_input_tokens
                if default_input_tokens is not None
                else fallback_token_count(fallback_input_chars)
            )

        self._handle.update(
            model=model_name,
            output=output,
            usage_details={"input": in_tok, "output": out_tok},
            cost_details=estimate_cost_breakdown_usd(model_name, in_tok, out_tok),
        )
        return in_tok, out_tok

    def record_schema_failure(
        self,
        model_name: str,
        exc: Exception,
        *,
        response: Any = None,
        fallback_input_chars: int = 0,
    ) -> None:
        """Record usage and mark the span failed on structured-output parse errors."""
        in_tok, out_tok = extract_usage_tokens(response)
        if in_tok == 0 and out_tok == 0:
            in_tok = fallback_token_count(fallback_input_chars)

        self.failure_recorded = True
        self._handle.update(
            model=model_name,
            level="ERROR",
            status_message=str(exc),
            usage_details={"input": in_tok, "output": out_tok},
            cost_details=estimate_cost_breakdown_usd(model_name, in_tok, out_tok),
        )

    def reset_stream_attempt(self, model_name: str) -> None:
        """Reset per-model stream accumulators before starting a stream attempt."""
        self._stream_model = model_name
        self._stream_in_tokens = 0
        self._stream_out_tokens = 0
        self._stream_parts = []
        self._first_token_at = None

    @property
    def has_emitted_tokens(self) -> bool:
        """Return True if the active stream attempt has already yielded text."""
        return bool(self._stream_parts)

    def track_stream_part(self, part: Any) -> str | None:
        """Record token metadata and TTFT from a stream chunk, returning its text delta."""
        p_in, p_out = extract_usage_tokens(part)
        self._stream_in_tokens = p_in or self._stream_in_tokens
        self._stream_out_tokens = p_out or self._stream_out_tokens
        delta = getattr(part, "text", None)
        if delta:
            if self._first_token_at is None:
                self._first_token_at = datetime.now(UTC)
            self._stream_parts.append(delta)
        return delta

    def finish_stream(self, model_name: str, *, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Record final stream token usage, cost, and TTFT completion timestamp."""
        full_text = "".join(self._stream_parts)
        in_tok = self._stream_in_tokens
        out_tok = self._stream_out_tokens
        if in_tok == 0 and out_tok == 0:
            in_tok = fallback_token_count(len(system_prompt) + len(user_prompt))
            out_tok = fallback_token_count(len(full_text)) if full_text else 0

        cost_details = estimate_cost_breakdown_usd(model_name, in_tok, out_tok)
        self._handle.update(
            model=model_name,
            output=full_text,
            completion_start_time=self._first_token_at,
            usage_details={"input": in_tok, "output": out_tok},
            cost_details=cost_details,
        )
        return {
            "model": model_name,
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "cost_usd": cost_details["total"],
        }


class LLMEmbeddingObserver:
    """Telemetry recorder bound to an active Langfuse/OTel embedding observation."""

    def __init__(self, handle: TraceObservationHandle, model: str) -> None:
        """Bind a trace handle and embedding model name."""
        self._handle = handle
        self._model = model

    def record_error(self, exc: Exception, error_type: str | None = None) -> None:
        """No-op hook retained for uniform error call sites; span failure is recorded on exit."""

    def record_item_usage(self, response: Any, formatted_text: str) -> int:
        """Extract or estimate input tokens for one embedding call."""
        in_tok, _ = extract_usage_tokens(response)
        return in_tok or fallback_token_count(len(formatted_text))

    def record_success(self, *, input_tokens: int, output_data: dict[str, Any]) -> None:
        """Update the embedding span with output metadata, token usage, and USD cost."""
        self._handle.update(
            output=output_data,
            usage_details={"input": input_tokens},
            cost_details=estimate_cost_breakdown_usd(self._model, input_tokens, 0),
        )


@contextmanager
def observe_llm_generation(
    span_name: str,
    operation: str,
    *,
    model: str,
    temperature: float,
    input_data: Any,
    tracer: TelemetryTracer | None = None,
) -> Generator[LLMGenerationObserver]:
    """Open a traced generation span and automatically mark unhandled exceptions as failed."""
    active_tracer = tracer or get_tracer()
    with active_tracer.observe(
        "generation",
        span_name,
        model=model,
        model_parameters={"temperature": temperature},
        input_data=input_data,
    ) as handle:
        observer = LLMGenerationObserver(handle)
        try:
            yield observer
        except Exception as exc:
            observer.mark_failed(exc)
            raise


@contextmanager
def observe_llm_embedding(
    span_name: str,
    operation: str,
    *,
    model: str,
    input_data: Any,
    tracer: TelemetryTracer | None = None,
) -> Generator[LLMEmbeddingObserver]:
    """Open a traced embedding span and automatically mark unhandled exceptions as failed."""
    active_tracer = tracer or get_tracer()
    with active_tracer.observe(
        "embedding",
        span_name,
        model=model,
        input_data=input_data,
    ) as handle:
        observer = LLMEmbeddingObserver(handle, model)
        try:
            yield observer
        except Exception as exc:
            handle.update(level="ERROR", status_message=str(exc))
            raise
