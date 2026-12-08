"""Pruebas de integración reales contra repository, MongoDB y api-gateway (T8).

Se ejecutan únicamente cuando están definidas las variables de entorno:
- AI_IT_REPOSITORY_URL (p. ej. http://repository:8000 en backend_net)
- AI_IT_GATEWAY_URL (p. ej. http://api-gateway:8000 en backend_net)
"""

import os
import uuid

import httpx
import pytest

from app.clients.repository_cache import GraphqlTranslationCacheClient
from app.config import Settings
from app.llm import MockTranslationProvider
from app.main import create_app

REPO_URL = os.environ.get("AI_IT_REPOSITORY_URL", "").strip()
GATEWAY_URL = os.environ.get("AI_IT_GATEWAY_URL", "").strip()


@pytest.mark.integration
@pytest.mark.skipif(
    not REPO_URL, reason="Requiere AI_IT_REPOSITORY_URL apuntando a repository real"
)
async def test_integration_repository_persists_and_reuses_translations() -> None:
    """Verifica persistencia real en MongoDB (colección translations) vía repository GraphQL."""
    settings = Settings(
        repository_mode="graphql",
        repository_url=REPO_URL,
        repository_timeout_ms=5000,
        llm_provider="mock",
        ai_llm_model="integration-test-model",
    )
    cache_client = GraphqlTranslationCacheClient(settings)
    provider = MockTranslationProvider(model="integration-test-model")
    app = create_app(
        settings=settings,
        cache_client=cache_client,
        translation_provider=provider,
    )

    token = uuid.uuid4().hex[:10]
    first_text = f"A detective investigates a mystery in Starflix ({token})."
    second_text = f"An unforgettable sci-fi journey ({token})."

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            health_res = await client.get("/health")
            assert health_res.status_code == 200
            assert health_res.json()["repository"] == "connected"

            # 1ra solicitud: cache miss -> llama al LLM y persiste en repository.
            res_1 = await client.post(
                "/internal/ai/translate",
                json={
                    "text": first_text,
                    "targetLanguage": "es",
                    "contentType": "synopsis",
                    "movieTitle": "Starflix",
                },
            )
            assert res_1.status_code == 200
            body_1 = res_1.json()
            assert body_1["cached"] is False
            assert body_1["translatedText"] == f"[es] {first_text}"
            assert provider.calls == 1

            # 2da solicitud idéntica: cache hit real desde MongoDB -> 0 llamadas al LLM.
            res_2 = await client.post(
                "/internal/ai/translate",
                json={
                    "text": first_text,
                    "targetLanguage": "es",
                    "contentType": "synopsis",
                    "movieTitle": "Starflix",
                },
            )
            assert res_2.status_code == 200
            body_2 = res_2.json()
            assert body_2["cached"] is True
            assert body_2["translatedText"] == body_1["translatedText"]
            assert provider.calls == 1

            # Lote mixto: 1 texto ya persistido + 1 nuevo respetando el orden 1:1.
            res_batch = await client.post(
                "/internal/ai/translate",
                json={
                    "texts": [second_text, first_text],
                    "targetLanguage": "es",
                    "contentType": "synopsis",
                    "movieTitle": "Starflix",
                },
            )
            assert res_batch.status_code == 200
            batch_body = res_batch.json()
            assert batch_body["cachedCount"] == 1
            assert batch_body["translations"] == [
                {"translatedText": f"[es] {second_text}", "cached": False},
                {"translatedText": f"[es] {first_text}", "cached": True},
            ]
            assert provider.calls == 2
            assert provider.received_batches[-1] == [second_text]
    finally:
        await cache_client.close()


@pytest.mark.integration
@pytest.mark.skipif(
    not GATEWAY_URL,
    reason="Requiere AI_IT_GATEWAY_URL apuntando a api-gateway real",
)
async def test_integration_gateway_to_ai_service_end_to_end() -> None:
    """Verifica el flujo real api-gateway -> ai-service -> Gemini -> repository."""
    token = uuid.uuid4().hex[:8]
    payload = {
        "text": f"Dom Cobb leads a daring heist inside Inception ({token}).",
        "targetLanguage": "es",
        "contentType": "synopsis",
        "movieTitle": "Inception",
        "preserveTitle": True,
    }

    async with httpx.AsyncClient(base_url=GATEWAY_URL, timeout=35.0) as client:
        # 1ra solicitud: traduce con Gemini real y guarda en caché.
        res_1 = await client.post("/api/ai/translate", json=payload)
        assert res_1.status_code == 200, res_1.text
        body_1 = res_1.json()
        assert body_1["cached"] is False
        assert body_1["targetLanguage"] == "es"
        assert "Inception" in body_1["translatedText"]

        # 2da solicitud: devuelve exactamente la misma traducción desde caché persistida.
        res_2 = await client.post("/api/ai/translate", json=payload)
        assert res_2.status_code == 200, res_2.text
        body_2 = res_2.json()
        assert body_2["cached"] is True
        assert body_2["translatedText"] == body_1["translatedText"]

        # Idioma no soportado: 400 BAD_USER_INPUT uniforme.
        res_bad = await client.post(
            "/api/ai/translate",
            json={"text": "Hello", "targetLanguage": "ja"},
        )
        assert res_bad.status_code == 400
        assert res_bad.json()["error"]["code"] == "BAD_USER_INPUT"

        # Chat fuera del alcance de traducción: 501 NOT_IMPLEMENTED propagado por el gateway.
        res_chat = await client.post("/api/ai/chat", json={"message": "hola"})
        assert res_chat.status_code == 501
        assert res_chat.json()["error"]["code"] == "NOT_IMPLEMENTED"

        # El resto de las rutas del gateway siguen operativas.
        res_status = await client.get("/api/system/status")
        assert res_status.status_code == 200
