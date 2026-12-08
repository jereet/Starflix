"""Pruebas unitarias de TranslationService (T5)."""

import pytest

from app.clients.repository_cache import MockTranslationCacheClient
from app.config import Settings
from app.errors import BadUserInputError, LLMUnavailableError
from app.llm import MockTranslationProvider, TranslationOptions
from app.schemas.translate import (
    TranslateBatchResponse,
    TranslateRequest,
    TranslateSingleResponse,
)
from app.services.translation_service import (
    TranslationService,
    compute_cache_id,
    compute_source_hash,
)


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "repository_mode": "mock",
        "llm_provider": "mock",
        "ai_llm_model": "gemma-4-26b-a4b-it",
        "ai_llm_max_batch_size": 5,
        "ai_max_text_length": 200,
        "ai_supported_languages": "es,en,pt,fr,de,it",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


async def test_single_translation_caches_and_reuses_without_calling_llm_again() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    service = TranslationService(_make_settings(), cache, provider)

    req = TranslateRequest.model_validate(
        {
            "text": "A thief who steals corporate secrets.",
            "targetLanguage": "es",
            "contentType": "synopsis",
            "movieTitle": "Inception",
        }
    )

    first = await service.translate(req, request_id="req-1")
    assert isinstance(first, TranslateSingleResponse)
    assert first.translated_text == "[es] A thief who steals corporate secrets."
    assert first.cached is False
    assert first.target_language == "es"
    assert first.model == "gemma-4-26b-a4b-it"
    assert provider.calls == 1
    assert cache.save_calls == 1

    # Segunda solicitud idéntica: cache hit puro, 0 llamadas al LLM.
    second = await service.translate(req, request_id="req-2")
    assert isinstance(second, TranslateSingleResponse)
    assert second.translated_text == first.translated_text
    assert second.cached is True
    assert provider.calls == 1
    assert cache.save_calls == 1


async def test_batch_partial_cache_hit_and_order_preservation() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    service = TranslationService(_make_settings(), cache, provider)

    # Precalentamos dos textos en caché.
    warmup = TranslateRequest.model_validate(
        {"texts": ["Great movie!", "Loved the ending."], "targetLanguage": "es"}
    )
    await service.translate(warmup)
    assert provider.calls == 1

    # Ahora mezclamos los 2 cacheados con 2 nuevos en distinto orden.
    mixed = TranslateRequest.model_validate(
        {
            "texts": [
                "New review one",
                "Loved the ending.",
                "New review two",
                "Great movie!",
            ],
            "targetLanguage": "es",
        }
    )
    response = await service.translate(mixed)
    assert isinstance(response, TranslateBatchResponse)
    assert provider.calls == 2
    # El proveedor solo debe recibir los 2 misses.
    assert provider.received_batches[-1] == ["New review one", "New review two"]
    assert response.cached_count == 2
    assert [(item.translated_text, item.cached) for item in response.translations] == [
        ("[es] New review one", False),
        ("[es] Loved the ending.", True),
        ("[es] New review two", False),
        ("[es] Great movie!", True),
    ]


async def test_batch_deduplicates_identical_texts_before_calling_llm() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    service = TranslationService(_make_settings(), cache, provider)

    req = TranslateRequest.model_validate(
        {
            "texts": ["Masterpiece!", "Masterpiece!", "Boring."],
            "targetLanguage": "es",
        }
    )
    response = await service.translate(req)
    assert isinstance(response, TranslateBatchResponse)
    assert provider.calls == 1
    assert provider.received_batches[0] == ["Masterpiece!", "Boring."]
    assert response.cached_count == 0
    assert [item.translated_text for item in response.translations] == [
        "[es] Masterpiece!",
        "[es] Masterpiece!",
        "[es] Boring.",
    ]


async def test_same_source_and_target_language_short_circuits_without_cache_or_llm() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    service = TranslationService(_make_settings(), cache, provider)

    req = TranslateRequest.model_validate(
        {
            "text": "Una obra maestra del cine moderno.",
            "sourceLanguage": "es-AR",
            "targetLanguage": "es",
        }
    )
    response = await service.translate(req)
    assert isinstance(response, TranslateSingleResponse)
    assert response.translated_text == "Una obra maestra del cine moderno."
    assert response.cached is False
    assert provider.calls == 0
    assert cache.get_calls == 0
    assert cache.save_calls == 0


def test_cache_keys_isolate_language_model_and_context() -> None:
    src_hash = compute_source_hash("A dream within a dream.")
    base_opts = TranslationOptions(content_type="synopsis", movie_title="Inception")

    id_es = compute_cache_id(
        src_hash, target_language="es", model="gemma-4-26b-a4b-it", options=base_opts
    )
    id_es_again = compute_cache_id(
        src_hash,
        target_language="es",
        model="gemma-4-26b-a4b-it",
        options=TranslationOptions(content_type="synopsis", movie_title="  INCEPTION "),
    )
    id_pt = compute_cache_id(
        src_hash, target_language="pt", model="gemma-4-26b-a4b-it", options=base_opts
    )
    id_other_model = compute_cache_id(
        src_hash, target_language="es", model="gemini-2.5-flash-lite", options=base_opts
    )
    id_other_title = compute_cache_id(
        src_hash,
        target_language="es",
        model="gemma-4-26b-a4b-it",
        options=TranslationOptions(content_type="synopsis", movie_title="Tenet"),
    )

    assert id_es == id_es_again
    assert len({id_es, id_pt, id_other_model, id_other_title}) == 4


async def test_degrades_gracefully_when_cache_read_or_write_fails() -> None:
    cache = MockTranslationCacheClient(fail_on_read=True, fail_on_write=True)
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it")
    service = TranslationService(_make_settings(), cache, provider)

    req = TranslateRequest.model_validate({"text": "Amazing film.", "targetLanguage": "es"})
    response = await service.translate(req, request_id="req-degraded")

    assert isinstance(response, TranslateSingleResponse)
    assert response.translated_text == "[es] Amazing film."
    assert response.cached is False
    assert provider.calls == 1


async def test_propagates_503_when_llm_fails_on_cache_miss() -> None:
    cache = MockTranslationCacheClient()
    provider = MockTranslationProvider(model="gemma-4-26b-a4b-it", fail_with_unavailable=True)
    service = TranslationService(_make_settings(), cache, provider)

    req = TranslateRequest.model_validate({"text": "Amazing film.", "targetLanguage": "es"})
    with pytest.raises(LLMUnavailableError):
        await service.translate(req)

    assert cache.save_calls == 0


async def test_validates_supported_language_batch_size_and_text_length() -> None:
    service = TranslationService(
        _make_settings(ai_llm_max_batch_size=2, ai_max_text_length=20),
        MockTranslationCacheClient(),
        MockTranslationProvider(),
    )

    with pytest.raises(BadUserInputError, match="no está soportado"):
        await service.translate(
            TranslateRequest.model_validate({"text": "Hello", "targetLanguage": "ja"})
        )

    with pytest.raises(BadUserInputError, match="máximo permitido"):
        await service.translate(
            TranslateRequest.model_validate(
                {"texts": ["Uno", "Dos", "Tres"], "targetLanguage": "es"}
            )
        )

    with pytest.raises(BadUserInputError, match="20 caracteres"):
        await service.translate(
            TranslateRequest.model_validate({"text": "x" * 21, "targetLanguage": "es"})
        )
