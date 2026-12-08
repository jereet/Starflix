from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _client() -> TestClient:
    return TestClient(create_app(Settings()))


def test_health_responde_ok():
    res = _client().get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "service": "cleaning-service"}


def test_propaga_request_id_recibido():
    res = _client().get("/health", headers={"X-Request-Id": "abc-123"})
    assert res.headers["X-Request-Id"] == "abc-123"


def test_genera_request_id_si_no_llega():
    res = _client().get("/health")
    assert res.headers["X-Request-Id"]


def test_ruta_inexistente_usa_sobre_uniforme():
    res = _client().get("/internal/no-existe")
    assert res.status_code == 404
    assert res.json() == {
        "error": {"code": "ROUTE_NOT_FOUND", "message": "Ruta inexistente."}
    }
