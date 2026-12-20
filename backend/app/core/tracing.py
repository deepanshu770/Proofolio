"""Non-blocking LLM and pipeline tracing wrapper over Langfuse (v5/v2) and OpenTelemetry."""

import re
from collections.abc import Callable, Generator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from datetime import datetime
from functools import lru_cache
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger, scrub_secrets

logger = get_logger(__name__)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_ACTIVE_HANDLE: ContextVar["TraceObservationHandle | None"] = ContextVar(
    "prooffolio_active_trace_handle",
    default=None,
)
_OBSERVATION_V2_METHODS = {
    "generation": "generation",
    "embedding": "generation",
}


def _safe_call(action: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Execute a telemetry hook safely so export errors never interrupt user traffic."""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:  # noqa: BLE001
        logger.debug("telemetry_hook_failed", action=action, error=str(exc))
        return None


def _scrub_span_text(value: str) -> str:
    """Redact credentials and email addresses from span attribute strings."""
    return _EMAIL_RE.sub("[REDACTED_EMAIL]", scrub_secrets(value))


def _set_otel_attributes(otel_span: Any, attributes: dict[str, Any] | None) -> None:
    """Attach non-null metadata/update attributes onto an active OpenTelemetry span."""
    if otel_span is None or not attributes:
        return
    for key, val in attributes.items():
        if val is not None:
            _safe_call(
                "otel.set_attribute",
                otel_span.set_attribute,
                f"prooffolio.{key}",
                str(val)[:512],
            )


@contextmanager
def _bind_active_handle(handle: "TraceObservationHandle") -> Generator["TraceObservationHandle"]:
    """Bind `handle` as the active ContextVar trace handle for nested observations."""
    token = _ACTIVE_HANDLE.set(handle)
    try:
        yield handle
    finally:
        _ACTIVE_HANDLE.reset(token)


def mask_langfuse_otel_spans(*, params: Any) -> Any:
    """Redact secrets and email PII from Langfuse OTel span attributes prior to export."""
    try:
        from langfuse.types import MaskOtelSpansResult, OtelSpanPatch
    except ImportError:
        return None

    patches: dict[Any, Any] = {}
    for identifier, span in params.spans.items():
        replacements: dict[str, str] = {}
        for key, value in span.attributes.items():
            if isinstance(value, str):
                masked = _scrub_span_text(value)
                if masked != value:
                    replacements[key] = masked
        if replacements:
            patches[identifier] = OtelSpanPatch(set_attributes=replacements)

    return MaskOtelSpansResult(span_patches=patches) if patches else None


class TraceObservationHandle:
    """Uniform observation handle wrapping Langfuse v5 observations, v2 spans, and OTel spans."""

    def __init__(
        self,
        langfuse_client: Any | None = None,
        observation: Any | None = None,
        otel_span: Any | None = None,
    ) -> None:
        """Initialize a handle with optional Langfuse client, observation, and OTel span."""
        self._client = langfuse_client
        self._observation = observation
        self._otel_span = otel_span

    def update(
        self,
        *,
        input_data: Any = None,
        input: Any = None,
        output: Any = None,
        metadata: dict[str, Any] | None = None,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        usage_details: dict[str, int] | None = None,
        cost_details: dict[str, float] | None = None,
        completion_start_time: datetime | None = None,
        level: str | None = None,
        status_message: str | None = None,
        **extra: Any,
    ) -> None:
        """Update inputs, outputs, usage, cost, or status on the wrapped observation."""
        payload: dict[str, Any] = {
            "input": input if input is not None else input_data,
            "output": output,
            "metadata": metadata,
            "model": model,
            "model_parameters": model_parameters,
            "usage_details": usage_details,
            "cost_details": cost_details,
            "completion_start_time": completion_start_time,
            "level": level,
            "status_message": status_message,
            **extra,
        }
        filtered = {k: v for k, v in payload.items() if v is not None}
        if not filtered:
            return

        if self._observation is not None and hasattr(self._observation, "update"):
            _safe_call("observation.update", self._observation.update, **filtered)
        _set_otel_attributes(self._otel_span, filtered)

    @contextmanager
    def observation(
        self,
        as_type: str,
        name: str,
        *,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a child observation (Langfuse v5 native, v2 fallback, or no-op)."""
        if self._client is not None and hasattr(self._client, "start_as_current_observation"):
            obs_kwargs: dict[str, Any] = {
                "name": name,
                "as_type": as_type,
                "input": input_data,
                "metadata": metadata,
            }
            if model is not None:
                obs_kwargs["model"] = model
            if model_parameters is not None:
                obs_kwargs["model_parameters"] = model_parameters

            cm = _safe_call(
                f"langfuse.start_{as_type}",
                self._client.start_as_current_observation,
                **obs_kwargs,
            )
            if cm is not None:
                with cm as obs, _bind_active_handle(
                    TraceObservationHandle(self._client, obs, None)
                ) as handle:
                    yield handle
                return

        v2_method_name = _OBSERVATION_V2_METHODS.get(as_type, "span")
        if self._observation is not None and hasattr(self._observation, v2_method_name):
            creator = getattr(self._observation, v2_method_name)
            kwargs: dict[str, Any] = {"name": name, "input": input_data, "metadata": metadata}
            if model is not None and v2_method_name == "generation":
                kwargs["model"] = model

            child = _safe_call(f"observation.{v2_method_name}", creator, **kwargs)
            try:
                with _bind_active_handle(
                    TraceObservationHandle(self._client, child, None)
                ) as handle:
                    yield handle
            finally:
                if child is not None and hasattr(child, "end"):
                    _safe_call(f"observation.{v2_method_name}.end", child.end)
            return

        yield TraceObservationHandle()

    @contextmanager
    def span(
        self,
        name: str,
        *,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a generic `span` child observation."""
        with self.observation("span", name, input_data=input_data, metadata=metadata) as handle:
            yield handle

    @contextmanager
    def chain(
        self,
        name: str,
        *,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a `chain` child observation for multi-step orchestration."""
        with self.observation("chain", name, input_data=input_data, metadata=metadata) as handle:
            yield handle

    @contextmanager
    def retriever(
        self,
        name: str,
        *,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a `retriever` child observation for search/retrieval calls."""
        with self.observation("retriever", name, input_data=input_data, metadata=metadata) as handle:
            yield handle

    @contextmanager
    def guardrail(
        self,
        name: str,
        *,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a `guardrail` child observation for sanitization/safety checks."""
        with self.observation("guardrail", name, input_data=input_data, metadata=metadata) as handle:
            yield handle

    @contextmanager
    def embedding(
        self,
        name: str,
        *,
        model: str | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open an `embedding` child observation for vector embedding calls."""
        with self.observation(
            "embedding", name, model=model, input_data=input_data, metadata=metadata
        ) as handle:
            yield handle

    @contextmanager
    def generation(
        self,
        name: str,
        *,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator["TraceObservationHandle"]:
        """Open a `generation` child observation for LLM completion calls."""
        with self.observation(
            "generation",
            name,
            model=model,
            model_parameters=model_parameters,
            input_data=input_data,
            metadata=metadata,
        ) as handle:
            yield handle


def _stringify_metadata(metadata: dict[str, Any] | None) -> dict[str, str] | None:
    """Convert non-null metadata values to <=200-char strings for Langfuse propagation."""
    if not metadata:
        return None
    return {
        str(k): str(v)[:200]
        for k, v in metadata.items()
        if v is not None
    }


class TelemetryTracer:
    """Non-blocking wrapper combining Langfuse v5/v2 LLM tracing and optional OpenTelemetry."""

    def __init__(
        self,
        langfuse_client: Any | None = None,
        otel_tracer: Any | None = None,
        enabled: bool | None = None,
    ) -> None:
        """Initialize tracing clients from settings or injected test doubles."""
        settings = get_settings()
        self._langfuse = langfuse_client
        self._otel_tracer = otel_tracer
        self._enabled = (
            enabled
            if enabled is not None
            else bool(
                settings.LANGFUSE_ENABLED
                and settings.LANGFUSE_PUBLIC_KEY
                and settings.LANGFUSE_SECRET_KEY
            )
        )

        if self._langfuse is None and self._enabled:
            self._langfuse = _safe_call("langfuse.init", self._init_langfuse, settings)

        if (
            self._otel_tracer is None
            and settings.OTEL_ENABLED
            and settings.OTEL_EXPORTER_OTLP_ENDPOINT
        ):
            self._otel_tracer = _safe_call("otel.init", self._init_otel, settings)

    @staticmethod
    def _init_langfuse(settings: Any) -> Any:
        """Instantiate the Langfuse client with PII/secret OTel span masking enabled."""
        from langfuse import Langfuse

        base_url = settings.LANGFUSE_BASE_URL or settings.LANGFUSE_HOST
        return Langfuse(
            public_key=settings.LANGFUSE_PUBLIC_KEY,
            secret_key=settings.LANGFUSE_SECRET_KEY,
            base_url=base_url,
            environment=settings.ENVIRONMENT,
            tracing_enabled=True,
            mask_otel_spans=mask_langfuse_otel_spans,
        )

    @staticmethod
    def _init_otel(settings: Any) -> Any:
        """Configure and return an OpenTelemetry OTLP HTTP tracer."""
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        provider = TracerProvider(resource=Resource.create({"service.name": "prooffolio-api"}))
        exporter = OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        return trace.get_tracer("prooffolio")

    @property
    def is_active(self) -> bool:
        """Return True when either Langfuse or OpenTelemetry tracing is configured."""
        return self._langfuse is not None or self._otel_tracer is not None

    @contextmanager
    def _propagate_context(
        self,
        *,
        trace_name: str,
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        metadata: dict[str, Any] | None = None,
        environment: str | None = None,
    ) -> Generator[None]:
        """Propagate trace-level attributes across nested Langfuse v5 observations."""
        if self._langfuse is None or not hasattr(self._langfuse, "start_as_current_observation"):
            yield
            return

        try:
            from langfuse import propagate_attributes

            cm = propagate_attributes(
                user_id=user_id,
                session_id=session_id,
                tags=tags,
                metadata=_stringify_metadata(metadata),
                trace_name=trace_name,
                environment=environment or get_settings().ENVIRONMENT,
            )
        except Exception as exc:  # noqa: BLE001
            logger.debug("telemetry_hook_failed", action="propagate_attributes", error=str(exc))
            cm = nullcontext()

        with cm:
            yield

    @contextmanager
    def _open_otel_span(
        self,
        name: str,
        metadata: dict[str, Any] | None,
    ) -> Generator[Any | None]:
        """Start and manage an optional OpenTelemetry root span."""
        if self._otel_tracer is None:
            yield None
            return

        otel_cm = _safe_call("otel.start_span", self._otel_tracer.start_as_current_span, name)
        otel_span = _safe_call("otel.enter", otel_cm.__enter__) if otel_cm is not None else None
        _set_otel_attributes(otel_span, metadata)
        try:
            yield otel_span
        finally:
            if otel_cm is not None:
                _safe_call("otel.exit", otel_cm.__exit__, None, None, None)

    @contextmanager
    def trace_request(
        self,
        name: str,
        *,
        as_type: str = "chain",
        user_id: str | None = None,
        session_id: str | None = None,
        tags: list[str] | None = None,
        environment: str | None = None,
        metadata: dict[str, Any] | None = None,
        input_data: Any = None,
    ) -> Generator[TraceObservationHandle]:
        """Start a root trace for a pipeline request (chat, JD analysis, or ingestion)."""
        with self._open_otel_span(name, metadata) as otel_span:
            if self._langfuse is not None and hasattr(
                self._langfuse, "start_as_current_observation"
            ):
                cm = _safe_call(
                    "langfuse.start_root",
                    self._langfuse.start_as_current_observation,
                    name=name,
                    as_type=as_type,
                    input=input_data,
                    metadata=metadata,
                )
                if cm is not None:
                    with (
                        cm as root_obs,
                        self._propagate_context(
                            trace_name=name,
                            user_id=user_id,
                            session_id=session_id,
                            tags=tags,
                            metadata=metadata,
                            environment=environment,
                        ),
                        _bind_active_handle(
                            TraceObservationHandle(self._langfuse, root_obs, otel_span)
                        ) as handle,
                    ):
                        yield handle
                    return

            if self._langfuse is not None and hasattr(self._langfuse, "trace"):
                root_obs = _safe_call(
                    "langfuse.trace",
                    self._langfuse.trace,
                    name=name,
                    user_id=user_id,
                    session_id=session_id,
                    tags=tags,
                    input=input_data,
                    metadata=metadata,
                )
                try:
                    with _bind_active_handle(
                        TraceObservationHandle(self._langfuse, root_obs, otel_span)
                    ) as handle:
                        yield handle
                finally:
                    if root_obs is not None and hasattr(root_obs, "end"):
                        _safe_call("langfuse.trace.end", root_obs.end)
                return

            yield TraceObservationHandle(otel_span=otel_span)

    @contextmanager
    def observe(
        self,
        as_type: str,
        name: str,
        *,
        model: str | None = None,
        model_parameters: dict[str, Any] | None = None,
        input_data: Any = None,
        metadata: dict[str, Any] | None = None,
    ) -> Generator[TraceObservationHandle]:
        """Create a child observation attached to the currently active trace if present."""
        active = _ACTIVE_HANDLE.get()
        target = active
        if target is None and (
            self._langfuse is not None and hasattr(self._langfuse, "start_as_current_observation")
        ):
            target = TraceObservationHandle(self._langfuse, None, None)

        if target is None:
            yield TraceObservationHandle()
            return

        with target.observation(
            as_type,
            name,
            model=model,
            model_parameters=model_parameters,
            input_data=input_data,
            metadata=metadata,
        ) as handle:
            yield handle

    def flush(self) -> None:
        """Flush buffered trace events to Langfuse if supported."""
        if self._langfuse is not None and hasattr(self._langfuse, "flush"):
            _safe_call("langfuse.flush", self._langfuse.flush)

    def shutdown(self) -> None:
        """Flush pending telemetry and shut down the Langfuse client."""
        self.flush()
        if self._langfuse is not None and hasattr(self._langfuse, "shutdown"):
            _safe_call("langfuse.shutdown", self._langfuse.shutdown)


@lru_cache(maxsize=1)
def get_tracer() -> TelemetryTracer:
    """Return the cached singleton TelemetryTracer."""
    return TelemetryTracer()
