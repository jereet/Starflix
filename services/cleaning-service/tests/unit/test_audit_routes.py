import httpx
from fastapi.testclient import TestClient

from app.api.audit import ANOMALY_TYPES
from app.clients.repository_graphql import RepositoryGraphQLClient
from app.config import Settings
from app.main import create_app

_ENTRY = {
    "id": "abc",
    "runId": "run_1",
    "anomalyType": "llm_rating_inference",
    "collection": "reviews",
    "documentId": "573a",
    "documentLabel": None,
    "field": "rating",
    "before": None,
    "after": 4,
    "reason": "Comentario elogioso",
    "llm": {
        "model": "gemma-4-26b-a4b-it",
        "justification": "Comentario elogioso",
        "confidence": 0.8,
        "sourceComment": "Great movie",
    },
    "status": "inferred",
    "createdAt": "2026-12-08T10:00:00Z",
}


def _client(handler) -> TestClient:
    repo = RepositoryGraphQLClient(Settings(), transport=httpx.MockTransport(handler))
    return TestClient(create_app(Settings(), repository=repo))


def _graphql(data: dict) -> httpx.Response:
    return httpx.Response(200, json={"data": data})


def test_summary_respeta_contrato_del_frontend():
    def handler(_request: httpx.Request) -> httpx.Response:
        return _graphql(
            {
                "auditSummary": {
                    "runId": "run_1",
                    "curationStatus": "running",
                    "totalRecords": 3,
                    "byType": {"spam_review": 3, "invalid_date": 5},
                    "byTypeAndStatus": {
                        "spam_review": {"removed": 3},
                        "invalid_date": {"fixed": 4, "removed": 1},
                    },
                    "updatedAt": "2026-12-08T10:00:00Z",
                }
            }
        )

    body = _client(handler).get("/internal/audit/summary").json()
    assert set(body) == {
        "runId", "curationStatus", "totalRecords", "byType", "byTypeAndStatus", "updatedAt",
    }
    assert body["curationStatus"] == "running"
    assert set(body["byType"]) == set(ANOMALY_TYPES)
    assert body["byType"]["spam_review"] == 3
    assert body["byType"]["duplicate_movie"] == 0
    assert body["byType"]["invalid_review_user"] == 0
    assert set(body["byTypeAndStatus"]) == set(ANOMALY_TYPES)
    assert body["byTypeAndStatus"]["invalid_date"] == {"fixed": 4, "removed": 1}
    assert body["byTypeAndStatus"]["duplicate_movie"] == {}


def test_summary_sin_registros_devuelve_ceros():
    def handler(_request: httpx.Request) -> httpx.Response:
        return _graphql(
            {
                "auditSummary": {
                    "runId": None,
                    "curationStatus": "pending",
                    "totalRecords": 0,
                    "byType": {},
                    "updatedAt": None,
                }
            }
        )

    body = _client(handler).get("/internal/audit/summary").json()
    assert body["runId"] is None and body["totalRecords"] == 0
    assert all(count == 0 for count in body["byType"].values())
    assert all(statuses == {} for statuses in body["byTypeAndStatus"].values())


def test_entries_mapea_items_y_paginacion():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured.update(json.loads(request.content)["variables"])
        return _graphql(
            {
                "auditEntries": {
                    "items": [_ENTRY],
                    "page": 2,
                    "limit": 10,
                    "total": 11,
                    "totalPages": 2,
                    "hasNextPage": False,
                    "hasPrevPage": True,
                }
            }
        )

    res = _client(handler).get(
        "/internal/audit/entries", params={"type": "llm_rating_inference", "page": 2, "limit": 10}
    )
    assert res.status_code == 200
    assert captured == {"anomalyType": "llm_rating_inference", "page": 2, "limit": 10}
    body = res.json()
    assert body["items"][0] == _ENTRY
    assert (body["page"], body["totalPages"], body["hasPrevPage"]) == (2, 2, True)


def test_entries_aplica_valores_por_defecto():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured.update(json.loads(request.content)["variables"])
        return _graphql(
            {
                "auditEntries": {
                    "items": [],
                    "page": 1,
                    "limit": 20,
                    "total": 0,
                    "totalPages": 0,
                    "hasNextPage": False,
                    "hasPrevPage": False,
                }
            }
        )

    assert _client(handler).get("/internal/audit/entries").status_code == 200
    assert captured == {"anomalyType": None, "page": 1, "limit": 20}


def test_entries_rechaza_parametros_invalidos():
    def handler(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("no debería consultar repository")

    client = _client(handler)
    for params in ({"type": "otro"}, {"page": 0}, {"limit": 101}, {"limit": "x"}):
        res = client.get("/internal/audit/entries", params=params)
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "BAD_USER_INPUT"


def test_repository_caido_responde_503_estructurado():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    res = _client(handler).get("/internal/audit/summary")
    assert res.status_code == 503
    assert res.json()["error"]["code"] == "REPOSITORY_UNAVAILABLE"
