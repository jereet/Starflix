import json

import httpx
import pytest

from app.clients.repository_graphql import (
    RepositoryError,
    RepositoryGraphQLClient,
    RepositoryUnavailableError,
)
from app.config import Settings


def _client(handler) -> RepositoryGraphQLClient:
    return RepositoryGraphQLClient(Settings(), transport=httpx.MockTransport(handler))


async def test_lee_estado_de_curacion():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/internal/graphql"
        return httpx.Response(
            200,
            json={
                "data": {
                    "systemState": {
                        "curation": {
                            "status": "done",
                            "startedAt": "2026-12-08T10:00:00Z",
                            "finishedAt": "2026-12-08T10:10:00Z",
                            "metrics": {"runId": "run_1"},
                        },
                        "dataVersion": "run_1",
                        "updatedAt": "2026-12-08T10:10:00Z",
                    }
                }
            },
        )

    state = await _client(handler).get_system_state()
    assert state.status == "done"
    assert state.data_version == "run_1"
    assert state.metrics == {"runId": "run_1"}


async def test_estado_sin_documento_se_toma_como_pending():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"systemState": {"curation": {}}}})

    state = await _client(handler).get_system_state()
    assert state.status == "pending"


async def test_envia_variables_del_lote_crudo():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "data": {
                    "rawMoviesBatch": {
                        "items": [{"id": "a", "raw": {"_id": {"$oid": "a"}, "year": "1994"}}],
                        "nextCursor": "a",
                        "hasMore": True,
                    }
                }
            },
        )

    batch = await _client(handler).raw_movies_batch("prev", 500)
    assert captured["variables"] == {"afterId": "prev", "limit": 500, "filter": None}
    assert batch.items == [{"_id": {"$oid": "a"}, "year": "1994"}]
    assert batch.next_cursor == "a" and batch.has_more


async def test_error_graphql_conserva_codigo():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"errors": [{"message": "duplicados", "extensions": {"code": "CONFLICT"}}]},
        )

    with pytest.raises(RepositoryError) as exc_info:
        await _client(handler).ensure_post_curation_indexes()
    assert exc_info.value.code == "CONFLICT"


async def test_base_caida_se_traduce_a_indisponible():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"errors": [{"message": "sin mongo", "extensions": {"code": "DATABASE_UNAVAILABLE"}}]},
        )

    with pytest.raises(RepositoryUnavailableError):
        await _client(handler).audit_summary()


async def test_falla_de_red_se_traduce_a_indisponible():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(RepositoryUnavailableError):
        await _client(handler).get_system_state()


async def test_http_5xx_se_traduce_a_indisponible():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="bad gateway")

    with pytest.raises(RepositoryUnavailableError):
        await _client(handler).get_system_state()


async def test_reviews_sin_parches_envia_null():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "data": {
                    "bulkCurateReviews": {
                        "matchedCount": 0,
                        "modifiedCount": 0,
                        "upsertedCount": 0,
                        "deletedCount": 2,
                    }
                }
            },
        )

    res = await _client(handler).bulk_curate_reviews(delete_ids=["x", "y"])
    assert captured["variables"] == {"patches": None, "deleteIds": ["x", "y"]}
    assert res["deletedCount"] == 2


async def test_lee_cuarentena_paginada():
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "data": {
                    "quarantinedMovies": {
                        "items": [{"id": "x", "raw": {"_quarantine": {"canonicalMovieId": "y"}}}],
                        "page": 2,
                        "totalPages": 2,
                        "hasNextPage": False,
                    }
                }
            },
        )

    res = await _client(handler).quarantined_movies(2, 100)
    assert "quarantinedMovies(page: $page, limit: $limit)" in captured["query"]
    assert captured["variables"] == {"page": 2, "limit": 100}
    assert res["items"][0]["raw"]["_quarantine"]["canonicalMovieId"] == "y"
