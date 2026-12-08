"""Pruebas unitarias de TranslationProvider, prompts, Gemini y Mock (T4)."""

import json
from typing import Any

import httpx
import pytest

from app.config import Settings
from app.errors import LLMUnavailableError
from app.llm import (
    GeminiTranslationProvider,
    LLMResponseError,
    MockTranslationProvider,
    TranslationOptions,
    build_translation_provider,
)
from app.llm.gemini import extract_answer
from app.llm.prompts import build_translation_prompt, parse_translations_payload


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "repository_mode": "mock",
        "llm_provider": "gemini",
        "gemini_api_key": "fake-gemini-key",
        "ai_llm_model": "gemma-4-26b-a4b-it",
        "ai_llm_timeout_ms": 5000,
        "ai_llm_max_attempts": 3,
        "ai_llm_backoff_cap_s": 1.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


async def _noop_sleep(_delay: float) -> None:
    return None


def _gemini_ok_response(parts: list[dict[str, Any]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": parts}}]},
    )


def test_prompt_includes_movie_title_proper_nouns_and_same_language_rule() -> None:
    prompt = build_translation_prompt(
        ["Dom Cobb steals secrets in Inception."],
        "es",
        TranslationOptions(
            content_type="synopsis",
            movie_title="Inception",
            preserve_title=True,
            source_language="en",
        ),
    )

    assert "español (es)" in prompt
    assert "inglés (en)" in prompt
    assert '"Inception"' in prompt
    assert "nombres propios" in prompt
    assert "ya está redactado en el idioma destino" in prompt


def test_parse_translations_payload_handles_fences_list_and_reordering() -> None:
    fenced = (
        '```json\n{"translations": [{"id": 1, "text": "Segunda"}, '
        '{"id": 0, "text": "Primera"}]}\n```'
    )
    assert parse_translations_payload(fenced, 2) == ["Primera", "Segunda"]

    raw_list = json.dumps([{"id": "0", "text": "Única"}])
    assert parse_translations_payload(raw_list, 1) == ["Única"]


@pytest.mark.parametrize(
    ("raw_text", "expected_count"),
    [
        ("", 1),
        ("no es json", 1),
        ('{"translations": "invalido"}', 1),
        ('{"translations": [{"id": 0, "text": "Solo uno"}]}', 2),
        ('{"translations": [{"id": 0, "text": "A"}, {"id": 0, "text": "B"}]}', 2),
        ('{"translations": [{"id": 5, "text": "Fuera de rango"}]}', 1),
        ('{"translations": [{"id": 0, "text": "   "}]}', 1),
        ('{"translations": [{"id": true, "text": "Bool"}]}', 1),
    ],
)
def test_parse_translations_payload_rejects_malformed_or_misaligned(
    raw_text: str,
    expected_count: int,
) -> None:
    with pytest.raises(LLMResponseError):
        parse_translations_payload(raw_text, expected_count)


def test_extract_answer_discards_thought_parts() -> None:
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {"thought": True, "text": "razonamiento interno"},
                        {"text": '{"translations":[{"id":0,"text":"Hola"}]}'},
                    ]
                }
            }
        ]
    }
    assert extract_answer(payload) == '{"translations":[{"id":0,"text":"Hola"}]}'

    with pytest.raises(LLMResponseError):
        extract_answer({"candidates": []})


async def test_gemini_provider_translates_batch_and_sends_expected_config() -> None:
    captured_headers: dict[str, str] = {}
    captured_body: dict[str, Any] = {}
    captured_path = ""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_headers, captured_body, captured_path
        captured_path = request.url.path
        captured_headers = dict(request.headers)
        captured_body = json.loads(request.content.decode("utf-8"))
        return _gemini_ok_response(
            [
                {"thought": True, "text": "thinking..."},
                {
                    "text": json.dumps(
                        {
                            "translations": [
                                {"id": 1, "text": "Me encantó el final."},
                                {
                                    "id": 0,
                                    "text": "Un cazador persigue replicantes en Blade Runner.",
                                },
                            ]
                        },
                        ensure_ascii=False,
                    )
                },
            ]
        )

    provider = GeminiTranslationProvider(
        _make_settings(),
        transport=httpx.MockTransport(handler),
        sleep=_noop_sleep,
    )
    try:
        assert provider.is_configured is True
        result = await provider.translate_batch(
            ["A hunter chases replicants in Blade Runner.", "Loved the ending."],
            "es",
            TranslationOptions(content_type="review", movie_title="Blade Runner"),
        )
    finally:
        await provider.close()

    assert result == [
        "Un cazador persigue replicantes en Blade Runner.",
        "Me encantó el final.",
    ]
    assert captured_path.endswith("/models/gemma-4-26b-a4b-it:generateContent")
    assert captured_headers.get("x-goog-api-key") == "fake-gemini-key"
    gen_cfg = captured_body["generationConfig"]
    assert gen_cfg["responseMimeType"] == "application/json"
    assert gen_cfg["thinkingConfig"] == {"thinkingLevel": "minimal"}
    assert gen_cfg["temperature"] == 0.1


async def test_gemini_provider_retries_on_503_and_429_then_succeeds() -> None:
    attempts = 0
    delays: list[float] = []

    async def record_sleep(delay: float) -> None:
        delays.append(delay)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, text="overloaded")
        if attempts == 2:
            return httpx.Response(429, text="rate limited")
        return _gemini_ok_response([{"text": '{"translations":[{"id":0,"text":"Éxito"}]}'}])

    provider = GeminiTranslationProvider(
        _make_settings(ai_llm_max_attempts=3),
        transport=httpx.MockTransport(handler),
        sleep=record_sleep,
    )
    try:
        result = await provider.translate_batch(["Success"], "es", TranslationOptions())
    finally:
        await provider.close()

    assert result == ["Éxito"]
    assert attempts == 3
    assert len(delays) == 2


async def test_gemini_provider_fails_fast_without_api_key_or_on_401() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, text="invalid key")

    no_key = GeminiTranslationProvider(
        _make_settings(gemini_api_key=""),
        transport=httpx.MockTransport(handler),
        sleep=_noop_sleep,
    )
    bad_key = GeminiTranslationProvider(
        _make_settings(gemini_api_key="wrong-key", ai_llm_max_attempts=3),
        transport=httpx.MockTransport(handler),
        sleep=_noop_sleep,
    )
    try:
        assert no_key.is_configured is False
        with pytest.raises(LLMUnavailableError):
            await no_key.translate_batch(["Hello"], "es", TranslationOptions())
        assert calls == 0

        with pytest.raises(LLMUnavailableError):
            await bad_key.translate_batch(["Hello"], "es", TranslationOptions())
        assert calls == 1
    finally:
        await no_key.close()
        await bad_key.close()


async def test_gemini_provider_exhausts_retries_on_misaligned_or_timeout() -> None:
    misaligned_calls = 0

    def misaligned_handler(request: httpx.Request) -> httpx.Response:
        nonlocal misaligned_calls
        misaligned_calls += 1
        return _gemini_ok_response([{"text": '{"translations":[{"id":0,"text":"Solo uno"}]}'}])

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    misaligned_provider = GeminiTranslationProvider(
        _make_settings(ai_llm_max_attempts=2),
        transport=httpx.MockTransport(misaligned_handler),
        sleep=_noop_sleep,
    )
    timeout_provider = GeminiTranslationProvider(
        _make_settings(ai_llm_max_attempts=2),
        transport=httpx.MockTransport(timeout_handler),
        sleep=_noop_sleep,
    )
    try:
        with pytest.raises(LLMUnavailableError):
            await misaligned_provider.translate_batch(["A", "B"], "es", TranslationOptions())
        assert misaligned_calls == 2

        with pytest.raises(LLMUnavailableError):
            await timeout_provider.translate_batch(["A"], "es", TranslationOptions())
    finally:
        await misaligned_provider.close()
        await timeout_provider.close()


async def test_gemini_provider_empty_batch_makes_no_calls() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    provider = GeminiTranslationProvider(
        _make_settings(),
        transport=httpx.MockTransport(handler),
        sleep=_noop_sleep,
    )
    try:
        assert await provider.translate_batch([], "es", TranslationOptions()) == []
    finally:
        await provider.close()

    assert calls == 0


async def test_mock_provider_and_factory() -> None:
    mock_provider = build_translation_provider(_make_settings(llm_provider="mock"))
    assert isinstance(mock_provider, MockTranslationProvider)
    assert mock_provider.is_configured is True

    translated = await mock_provider.translate_batch(["Hello"], "es", TranslationOptions())
    assert translated == ["[es] Hello"]
    assert mock_provider.calls == 1

    same_lang = await mock_provider.translate_batch(
        ["Hola"],
        "es",
        TranslationOptions(source_language="es"),
    )
    assert same_lang == ["Hola"]

    mock_provider.fail_with_unavailable = True
    with pytest.raises(LLMUnavailableError):
        await mock_provider.translate_batch(["Hello"], "es", TranslationOptions())

    gemini_provider = build_translation_provider(_make_settings(llm_provider="gemini"))
    assert isinstance(gemini_provider, GeminiTranslationProvider)
    await gemini_provider.close()
