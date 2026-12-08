"""Tests de contrato HTTP de POST /internal/ai/translate (T6)."""

import httpx
import pytest

from app.clients.repository_cache import MockTranslationCacheClient
from app.config import Settings
from app.llm import GeminiTranslationProvider, MockTranslationProvider
from app.main import REQUEST_ID_HEADER, create_app


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "repository_mode": "mock",
        "llm_provider": "mock",
        "ai_llm_model": "gemma-4-26b-a4b-it",
        "ai_llm_max_batch_size": 5,
        "ai_max_text_length": 500,
        "ai_supported_languages": "es,en,pt,fr,de,it",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


async def test_translate_single_synopsis_contract_and_cache_reuse() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    app = create_app(
        settings=_make_settings(),
        cache_client=cache,
        translation_provider=provider,
    )

    payload = {
        "text": "A thief who steals corporate secrets through dream-sharing technology.",
        "targetLanguage": "es",
        "contentType": "synopsis",
        "movieTitle": "Inception",
        "preserveTitle": True,
    }

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        first = await client.post(
            "/internal/ai/translate",
            json=payload,
            headers={REQUEST_ID_HEADER: "gw-req-001"},
        )
        second = await client.post(
            "/internal/ai/translate",
            json=payload,
            headers={REQUEST_ID_HEADER: "gw-req-002"},
        )

    assert first.status_code == 200
    assert first.headers[REQUEST_ID_HEADER] == "gw-req-001"
    first_body = first.json()
    assert first_body == {
        "translatedText": (
            "[es] A thief who steals corporate secrets through dream-sharing technology."
        ),
        "targetLanguage": "es",
        "cached": False,
        "model": "gemma-4-26b-a4b-it",
    }

    assert second.status_code == 200
    assert second.headers[REQUEST_ID_HEADER] == "gw-req-002"
    assert second.json() == {
        "translatedText": first_body["translatedText"],
        "targetLanguage": "es",
        "cached": True,
        "model": "gemma-4-26b-a4b-it",
    }
    assert provider.calls == 1


async def test_translate_reviews_batch_preserves_order_and_partial_cache() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    app = create_app(
        settings=_make_settings(),
        cache_client=cache,
        translation_provider=provider,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res_1 = await client.post(
            "/internal/ai/translate",
            json={
                "texts": ["Great cinematography.", "Unforgettable score."],
                "targetLanguage": "pt",
                "contentType": "review",
            },
        )
        res_2 = await client.post(
            "/internal/ai/translate",
            json={
                "texts": [
                    "A bit slow in the middle.",
                    "Unforgettable score.",
                    "Great cinematography.",
                ],
                "language": "PT-BR",
                "contentType": "review",
            },
        )

    assert res_1.status_code == 200
    assert res_1.json() == {
        "translations": [
            {"translatedText": "[pt] Great cinematography.", "cached": False},
            {"translatedText": "[pt] Unforgettable score.", "cached": False},
        ],
        "targetLanguage": "pt",
        "cachedCount": 0,
        "model": "gemma-4-26b-a4b-it",
    }

    assert res_2.status_code == 200
    assert res_2.json() == {
        "translations": [
            {"translatedText": "[pt] A bit slow in the middle.", "cached": False},
            {"translatedText": "[pt] Unforgettable score.", "cached": True},
            {"translatedText": "[pt] Great cinematography.", "cached": True},
        ],
        "targetLanguage": "pt",
        "cachedCount": 2,
        "model": "gemma-4-26b-a4b-it",
    }
    assert provider.calls == 2
    assert provider.received_batches[-1] == ["A bit slow in the middle."]


async def test_translate_language_switching_aliases_and_same_language_noop() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    app = create_app(
        settings=_make_settings(),
        cache_client=cache,
        translation_provider=provider,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res_es = await client.post(
            "/internal/ai/translate",
            json={"text": "Classic sci-fi.", "target_language": "es-AR"},
        )
        res_fr = await client.post(
            "/internal/ai/translate",
            json={"text": "Classic sci-fi.", "language": "fr"},
        )
        res_noop = await client.post(
            "/internal/ai/translate",
            json={
                "text": "Clásico de ciencia ficción.",
                "sourceLanguage": "es",
                "targetLanguage": "es",
            },
        )

    assert res_es.status_code == 200
    assert res_es.json()["targetLanguage"] == "es"
    assert res_es.json()["translatedText"] == "[es] Classic sci-fi."

    assert res_fr.status_code == 200
    assert res_fr.json()["targetLanguage"] == "fr"
    assert res_fr.json()["translatedText"] == "[fr] Classic sci-fi."
    assert res_fr.json()["cached"] is False

    assert res_noop.status_code == 200
    assert res_noop.json()["translatedText"] == "Clásico de ciencia ficción."
    assert res_noop.json()["cached"] is False
    assert provider.calls == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"text": "Hello"},
        {"targetLanguage": "es"},
        {"text": "   ", "targetLanguage": "es"},
        {"text": "Uno", "texts": ["Dos"], "targetLanguage": "es"},
        {"texts": [], "targetLanguage": "es"},
        {"texts": ["Uno", "  "], "targetLanguage": "es"},
        {"text": "Hello", "targetLanguage": "ja"},
        {"text": "x" * 501, "targetLanguage": "es"},
        {"texts": ["1", "2", "3", "4", "5", "6"], "targetLanguage": "es"},
    ],
)
async def test_translate_rejects_invalid_requests_with_400_uniform_error(
    payload: dict[str, object],
) -> None:
    provider = MockTranslationProvider()
    app = create_app(
        settings=_make_settings(),
        cache_client=MockTranslationCacheClient(),
        translation_provider=provider,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/internal/ai/translate", json=payload)

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "BAD_USER_INPUT"
    assert body["error"]["message"]
    assert provider.calls == 0


async def test_translate_degrades_with_503_when_gemini_fails_without_breaking_health() -> None:
    async def noop_sleep(_delay: float) -> None:
        return None

    settings = _make_settings(
        llm_provider="gemini",
        gemini_api_key="test-key",
        ai_llm_max_attempts=2,
    )
    failing_gemini = GeminiTranslationProvider(
        settings,
        transport=httpx.MockTransport(lambda req: httpx.Response(503, text="overloaded")),
        sleep=noop_sleep,
    )
    app = create_app(
        settings=settings,
        cache_client=MockTranslationCacheClient(),
        translation_provider=failing_gemini,
    )

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            translate_res = await client.post(
                "/internal/ai/translate",
                json={"text": "A blade runner must pursue replicants.", "targetLanguage": "es"},
            )
            health_res = await client.get("/health")
    finally:
        await failing_gemini.close()

    assert translate_res.status_code == 503
    assert translate_res.json()["error"]["code"] == "LLM_UNAVAILABLE"
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
