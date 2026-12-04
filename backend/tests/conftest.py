import os

import pytest

from app.core.config import get_settings
from app.core.tracing import get_tracer


@pytest.fixture(scope="session", autouse=True)
def disable_external_telemetry_in_tests() -> None:
    """Prevent test suites from emitting synthetic traces to live Langfuse/OTLP collectors."""
    os.environ["LANGFUSE_ENABLED"] = "false"
    os.environ["OTEL_ENABLED"] = "false"
    get_settings.cache_clear()
    get_tracer.cache_clear()
    yield
    get_tracer.cache_clear()
    get_settings.cache_clear()
