"""Unit tests for simplified GeminiService fallback, streaming, and embedding behavior."""

import types as py_types

import pytest
from google.genai.errors import APIError

from app.core.config import get_settings
from app.schemas.portfolio import CandidatePortfolioSchema
from app.services.gemini import GeminiService


def _sample_portfolio_json(name: str = "Ada Lovelace") -> str:
    return CandidatePortfolioSchema(
        full_name=name,
        headline="Systems Engineer",
        summary="Distributed storage and RAG systems.",
    ).model_dump_json()


async def test_structured_generation_falls_back_to_fast_model_on_503() -> None:
    """When GEMINI_MAIN_MODEL returns 503, structured extraction falls back to GEMINI_FAST_MODEL."""
    settings = get_settings()
    calls: list[str] = []

    async def _generate_content(model: str, contents: str, config) -> object:
        calls.append(model)
        if model == settings.GEMINI_MAIN_MODEL:
            raise APIError(503, {"error": {"message": "Main model unavailable"}})
        return py_types.SimpleNamespace(
            text=_sample_portfolio_json("Grace Hopper"),
            usage_metadata=py_types.SimpleNamespace(prompt_token_count=100, candidates_token_count=50),
        )

    fake_client = py_types.SimpleNamespace(
        aio=py_types.SimpleNamespace(
            models=py_types.SimpleNamespace(generate_content=_generate_content)
        )
    )
    service = GeminiService(client=fake_client, settings=settings)
    result = await service.extract_resume_schema("# Grace Hopper\nCompiler pioneer")

    assert result.full_name == "Grace Hopper"
    assert calls == [settings.GEMINI_MAIN_MODEL, settings.GEMINI_FAST_MODEL]


async def test_stream_grounded_chat_falls_back_before_first_token() -> None:
    """When GEMINI_MAIN_MODEL fails before emitting tokens, stream falls back to GEMINI_FAST_MODEL."""
    settings = get_settings()
    calls: list[str] = []

    async def _generate_content_stream(model: str, contents: str, config):
        calls.append(model)
        if model == settings.GEMINI_MAIN_MODEL:
            raise APIError(503, {"error": {"message": "Temporarily unavailable"}})

        async def _gen():
            yield py_types.SimpleNamespace(
                text="Verified answer [C1].",
                usage_metadata=py_types.SimpleNamespace(
                    prompt_token_count=120, candidates_token_count=12
                ),
            )

        return _gen()

    fake_client = py_types.SimpleNamespace(
        aio=py_types.SimpleNamespace(
            models=py_types.SimpleNamespace(generate_content_stream=_generate_content_stream)
        )
    )
    service = GeminiService(client=fake_client, settings=settings)
    chunks = [delta async for delta in service.stream_grounded_chat("sys", "usr")]

    assert chunks == ["Verified answer [C1]."]
    assert calls == [settings.GEMINI_MAIN_MODEL, settings.GEMINI_FAST_MODEL]
    assert service.last_stream_usage["model"] == settings.GEMINI_FAST_MODEL
    assert service.last_stream_usage["input_tokens"] == 120
    assert service.last_stream_usage["output_tokens"] == 12


async def test_embed_texts_retries_transient_error_and_embeds_individually(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """embed_texts retries once on 503 and sends each chunk as an individual string."""
    async def _no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr("app.services.gemini.asyncio.sleep", _no_sleep)

    attempts = 0
    seen_contents: list[str] = []

    async def _embed_content(model: str, contents: str, config) -> object:
        nonlocal attempts
        assert isinstance(contents, str)
        attempts += 1
        if attempts == 1:
            raise APIError(503, {"error": {"message": "Transient embed error"}})
        seen_contents.append(contents)
        return py_types.SimpleNamespace(
            embeddings=[py_types.SimpleNamespace(values=[0.02] * config.output_dimensionality)]
        )

    fake_client = py_types.SimpleNamespace(
        aio=py_types.SimpleNamespace(
            models=py_types.SimpleNamespace(embed_content=_embed_content)
        )
    )
    service = GeminiService(client=fake_client)
    vectors = await service.embed_texts([("Resume: Summary", "Built distributed systems.")])

    assert attempts == 2
    assert len(vectors) == 1
    assert len(vectors[0]) == 768
    assert seen_contents == ["title: Resume: Summary | text: Built distributed systems."]
