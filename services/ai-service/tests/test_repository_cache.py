"""Pruebas unitarias de TranslationCacheClient (GraphQL hacia repository) (T3)."""

import json

import httpx
import pytest

from app.clients.repository_cache import (
    CachedTranslation,
    GraphqlTranslationCacheClient,
    RepositoryCacheError,
    TranslationCacheWrite,
)
from app.config import Settings
from app.main import create_app
from tests.doubles import MockTranslationCacheClient, MockTranslationProvider


def _make_settings(**overrides: object) -> Settings:
    defaults: dict[str, object] = {
        "repository_url": "http://repository:8000",
        "repository_timeout_ms": 2000,
    }
    defaults.update(overrides)
    return Settings(**defaults)  # type: ignore[arg-type]


async def test_graphql_get_translations_returns_hits_and_deduplicates_ids() -> None:
    captured_payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.path == "/internal/graphql"
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        return httpx.Response(
            200,
            json={
                "data": {
                    "translations": [
                        {
                            "id": "hash-1",
                            "sourceHash": "src-1",
                            "language": "es",
                            "translated": "Hola mundo",
                            "model": "gemini-3.5-flash-lite",
                            "createdAt": "2026-12-08T10:00:00Z",
                        }
                    ]
                }
            },
        )

    client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(handler),
    )
    try:
        result = await client.get_translations(["hash-1", "hash-2", "hash-1"])
    finally:
        await client.close()

    assert len(captured_payloads) == 1
    assert captured_payloads[0]["variables"] == {"ids": ["hash-1", "hash-2"]}
    assert set(result.keys()) == {"hash-1"}
    assert result["hash-1"] == CachedTranslation(
        id="hash-1",
        source_hash="src-1",
        language="es",
        translated="Hola mundo",
        model="gemini-3.5-flash-lite",
        created_at="2026-12-08T10:00:00Z",
    )


async def test_graphql_empty_inputs_do_not_perform_http_calls() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(500)

    client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(handler),
    )
    try:
        assert await client.get_translations([]) == {}
        assert await client.get_translations(["   "]) == {}
        assert await client.save_translations([]) == 0
    finally:
        await client.close()

    assert calls == 0


async def test_graphql_save_translations_sends_camel_case_and_counts_writes() -> None:
    captured: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return httpx.Response(
            200,
            json={
                "data": {
                    "saveTranslations": {
                        "matchedCount": 1,
                        "modifiedCount": 1,
                        "upsertedCount": 1,
                        "deletedCount": 0,
                    }
                }
            },
        )

    client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(handler),
    )
    try:
        written = await client.save_translations(
            [
                TranslationCacheWrite(
                    id="hash-1",
                    source_hash="src-1",
                    language="es",
                    translated="Uno",
                    model="gemini-3.5-flash-lite",
                ),
                TranslationCacheWrite(
                    id="hash-2",
                    source_hash="src-2",
                    language="es",
                    translated="Dos",
                    model="gemini-3.5-flash-lite",
                ),
            ]
        )
    finally:
        await client.close()

    assert written == 2
    assert len(captured) == 1
    assert captured[0]["variables"] == {
        "entries": [
            {
                "id": "hash-1",
                "sourceHash": "src-1",
                "language": "es",
                "translated": "Uno",
                "model": "gemini-3.5-flash-lite",
            },
            {
                "id": "hash-2",
                "sourceHash": "src-2",
                "language": "es",
                "translated": "Dos",
                "model": "gemini-3.5-flash-lite",
            },
        ]
    }


async def test_graphql_check_health_handles_ok_503_and_network_errors() -> None:
    ok_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"status": "ok"})),
    )
    down_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(lambda req: httpx.Response(503)),
    )

    def raise_connect(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    net_err_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(raise_connect),
    )

    try:
        assert await ok_client.check_health() is True
        assert await down_client.check_health() is False
        assert await net_err_client.check_health() is False
    finally:
        await ok_client.close()
        await down_client.close()
        await net_err_client.close()


async def test_graphql_errors_timeout_http_500_and_bad_json_raise_cache_error() -> None:
    gql_error_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(
            lambda req: httpx.Response(
                200,
                json={
                    "data": None,
                    "errors": [
                        {
                            "message": "Mongo down",
                            "extensions": {"code": "DATABASE_UNAVAILABLE"},
                        }
                    ],
                },
            )
        ),
    )
    http_500_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(lambda req: httpx.Response(502, text="bad gateway")),
    )
    bad_json_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text="<html>oops</html>")),
    )

    def raise_timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    timeout_client = GraphqlTranslationCacheClient(
        _make_settings(),
        transport=httpx.MockTransport(raise_timeout),
    )

    try:
        with pytest.raises(RepositoryCacheError) as exc_info:
            await gql_error_client.get_translations(["hash-1"])
        assert exc_info.value.graphql_code == "DATABASE_UNAVAILABLE"

        with pytest.raises(RepositoryCacheError):
            await http_500_client.get_translations(["hash-1"])

        with pytest.raises(RepositoryCacheError):
            await bad_json_client.get_translations(["hash-1"])

        with pytest.raises(RepositoryCacheError):
            await timeout_client.get_translations(["hash-1"])
    finally:
        await gql_error_client.close()
        await http_500_client.close()
        await bad_json_client.close()
        await timeout_client.close()


async def test_mock_translation_cache_client_roundtrip_and_failure_injection() -> None:
    mock_client = MockTranslationCacheClient()

    assert await mock_client.check_health() is True
    assert await mock_client.get_translations(["k1"]) == {}

    written = await mock_client.save_translations(
        [
            TranslationCacheWrite(
                id="k1",
                source_hash="s1",
                language="es",
                translated="Primera",
                model="mock-model",
            )
        ]
    )
    assert written == 1

    # Escritura idempotente sobrescribe el valor previo para el mismo id.
    await mock_client.save_translations(
        [
            TranslationCacheWrite(
                id="k1",
                source_hash="s1",
                language="es",
                translated="Actualizada",
                model="mock-model",
            )
        ]
    )
    found = await mock_client.get_translations(["k1", "k2"])
    assert set(found.keys()) == {"k1"}
    assert found["k1"].translated == "Actualizada"

    mock_client.fail_on_read = True
    with pytest.raises(RepositoryCacheError):
        await mock_client.get_translations(["k1"])

    mock_client.fail_on_read = False
    mock_client.fail_on_write = True
    with pytest.raises(RepositoryCacheError):
        await mock_client.save_translations(
            [
                TranslationCacheWrite(
                    id="k2",
                    source_hash="s2",
                    language="es",
                    translated="Otra",
                    model="mock-model",
                )
            ]
        )


async def test_runtime_uses_graphql_client_and_health_reflects_repository() -> None:
    runtime_app = create_app(settings=_make_settings())
    assert isinstance(runtime_app.state.cache_client, GraphqlTranslationCacheClient)
    await runtime_app.state.cache_client.close()
    await runtime_app.state.translation_provider.close()

    unhealthy_mock = MockTranslationCacheClient(healthy=False)
    app = create_app(
        settings=_make_settings(),
        cache_client=unhealthy_mock,
        translation_provider=MockTranslationProvider(),
    )
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
    ) as http_client:
        response = await http_client.get("/health")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "REPOSITORY_UNAVAILABLE"
