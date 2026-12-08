"""Pruebas de errores uniformes, schemas, /health y /internal/ai/chat (T2)."""

import httpx
import pytest
from pydantic import ValidationError

from app.config import Settings
from app.errors import BadUserInputError, LLMUnavailableError
from app.main import REQUEST_ID_HEADER, create_app
from app.schemas.translate import (
    TranslateBatchResponse,
    TranslatedItem,
    TranslateRequest,
    TranslateSingleResponse,
    normalize_language_code,
)


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "repository_mode": "mock",
        "llm_provider": "mock",
        "gemini_api_key": "",
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


async def test_health_ok_in_mock_mode() -> None:
    app = create_app(settings=_make_settings())
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health", headers={REQUEST_ID_HEADER: "req-health-1"})

    assert response.status_code == 200
    assert response.headers[REQUEST_ID_HEADER] == "req-health-1"
    body = response.json()
    assert body == {
        "status": "ok",
        "service": "ai-service",
        "repository": "mock",
        "llm": {
            "provider": "mock",
            "model": "gemma-4-26b-a4b-it",
            "status": "mock",
        },
    }


async def test_health_reports_gemini_configured_and_unconfigured() -> None:
    async def healthy_repo() -> bool:
        return True

    app_unconfigured = create_app(
        settings=_make_settings(
            repository_mode="graphql", llm_provider="gemini", gemini_api_key=""
        ),
        repository_health_check=healthy_repo,
    )
    app_configured = create_app(
        settings=_make_settings(
            repository_mode="graphql",
            llm_provider="gemini",
            gemini_api_key="secret-key",
        ),
        repository_health_check=healthy_repo,
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_unconfigured),
        base_url="http://test",
    ) as client:
        res_unconf = await client.get("/health")
    assert res_unconf.status_code == 200
    assert res_unconf.json()["repository"] == "connected"
    assert res_unconf.json()["llm"]["status"] == "unconfigured"

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app_configured),
        base_url="http://test",
    ) as client:
        res_conf = await client.get("/health")
    assert res_conf.status_code == 200
    assert res_conf.json()["llm"]["status"] == "configured"


async def test_health_returns_503_when_repository_is_unavailable() -> None:
    async def failing_repo() -> bool:
        return False

    app = create_app(
        settings=_make_settings(repository_mode="graphql"),
        repository_health_check=failing_repo,
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/health")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "REPOSITORY_UNAVAILABLE"
    assert body["error"]["message"]


async def test_chat_stub_returns_501_uniform_error() -> None:
    app = create_app(settings=_make_settings())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post("/internal/ai/chat", json={"message": "hola"})

    assert response.status_code == 501
    assert response.headers[REQUEST_ID_HEADER]
    body = response.json()
    assert body["error"]["code"] == "NOT_IMPLEMENTED"
    assert "asistente" in body["error"]["message"].lower()


async def test_not_found_and_method_not_allowed_are_uniform() -> None:
    app = create_app(settings=_make_settings())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        res_404 = await client.get("/internal/ai/no-existe")
        res_405 = await client.get("/internal/ai/chat")

    assert res_404.status_code == 404
    assert res_404.json()["error"]["code"] == "ROUTE_NOT_FOUND"

    assert res_405.status_code == 405
    assert res_405.json()["error"]["code"] == "METHOD_NOT_ALLOWED"


async def test_validation_domain_and_unexpected_errors_are_uniform() -> None:
    app = create_app(settings=_make_settings())

    @app.post("/_test/validate")
    async def _test_validate(payload: TranslateRequest) -> dict[str, str]:
        return {"lang": payload.target_language}

    @app.get("/_test/bad-input")
    async def _test_bad_input() -> None:
        raise BadUserInputError("Idioma no soportado.")

    @app.get("/_test/llm-down")
    async def _test_llm_down() -> None:
        raise LLMUnavailableError()

    @app.get("/_test/boom")
    async def _test_boom() -> None:
        raise RuntimeError("detalle interno sensible")

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        res_invalid_json = await client.post(
            "/_test/validate",
            content="{malformed",
            headers={"Content-Type": "application/json"},
        )
        res_missing_fields = await client.post("/_test/validate", json={"text": "Hola"})
        res_bad = await client.get("/_test/bad-input")
        res_llm = await client.get("/_test/llm-down")
        res_boom = await client.get("/_test/boom")

    assert res_invalid_json.status_code == 400
    assert res_invalid_json.json()["error"]["code"] == "BAD_USER_INPUT"

    assert res_missing_fields.status_code == 400
    assert res_missing_fields.json()["error"]["code"] == "BAD_USER_INPUT"

    assert res_bad.status_code == 400
    assert res_bad.json() == {
        "error": {"code": "BAD_USER_INPUT", "message": "Idioma no soportado."}
    }

    assert res_llm.status_code == 503
    assert res_llm.json()["error"]["code"] == "LLM_UNAVAILABLE"

    assert res_boom.status_code == 500
    boom_body = res_boom.json()
    assert boom_body["error"]["code"] == "INTERNAL_ERROR"
    assert "detalle interno sensible" not in boom_body["error"]["message"]


def test_translate_request_single_and_batch_normalization() -> None:
    single = TranslateRequest.model_validate(
        {
            "text": "  A thief who steals corporate secrets.  ",
            "targetLanguage": "es-AR",
            "sourceLanguage": "EN_US",
            "contentType": "synopsis",
            "movieTitle": "  Inception ",
            "preserveTitle": True,
        }
    )
    assert single.is_batch is False
    assert single.items == ["A thief who steals corporate secrets."]
    assert single.target_language == "es"
    assert single.source_language == "en"
    assert single.content_type == "synopsis"
    assert single.movie_title == "Inception"

    batch = TranslateRequest.model_validate(
        {
            "texts": ["  Great movie! ", "Loved the ending."],
            "language": "PT-BR",
        }
    )
    assert batch.is_batch is True
    assert batch.items == ["Great movie!", "Loved the ending."]
    assert batch.target_language == "pt"
    assert batch.preserve_title is True

    alias_snake = TranslateRequest.model_validate({"text": "Hello", "target_language": "fr"})
    assert alias_snake.target_language == "fr"


@pytest.mark.parametrize(
    "payload",
    [
        {"targetLanguage": "es"},
        {"text": "   ", "targetLanguage": "es"},
        {"texts": [], "targetLanguage": "es"},
        {"texts": ["Ok", "   "], "targetLanguage": "es"},
        {"text": "Uno", "texts": ["Dos"], "targetLanguage": "es"},
        {"text": "Hola", "targetLanguage": "   "},
        {"text": "Hola", "targetLanguage": "spanish"},
        {"text": "Hola", "targetLanguage": "es", "contentType": "trailer"},
    ],
)
def test_translate_request_rejects_invalid_payloads(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TranslateRequest.model_validate(payload)


def test_normalize_language_code() -> None:
    assert normalize_language_code("ES") == "es"
    assert normalize_language_code("es-AR") == "es"
    assert normalize_language_code("pt_BR") == "pt"
    with pytest.raises(ValueError):
        normalize_language_code("1234")


def test_translate_responses_serialize_to_camel_case() -> None:
    single = TranslateSingleResponse(
        translated_text="Un ladrón...",
        target_language="es",
        cached=True,
        model="gemma-4-26b-a4b-it",
    )
    assert single.model_dump(mode="json") == {
        "translatedText": "Un ladrón...",
        "targetLanguage": "es",
        "cached": True,
        "model": "gemma-4-26b-a4b-it",
    }

    batch = TranslateBatchResponse(
        translations=[
            TranslatedItem(translated_text="Gran película", cached=True),
            TranslatedItem(translated_text="Me encantó el final", cached=False),
        ],
        target_language="es",
        cached_count=1,
        model="gemma-4-26b-a4b-it",
    )
    assert batch.model_dump(mode="json") == {
        "translations": [
            {"translatedText": "Gran película", "cached": True},
            {"translatedText": "Me encantó el final", "cached": False},
        ],
        "targetLanguage": "es",
        "cachedCount": 1,
        "model": "gemma-4-26b-a4b-it",
    }
