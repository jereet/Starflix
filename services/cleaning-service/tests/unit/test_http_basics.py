from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.pipeline.coordinator import CurationCoordinator, Snapshot
from tests.fakes import FakeLLM, FakeMcpConnector, FakeMcpSession, FakePublisher, FakeRepository


def _client() -> TestClient:
    return TestClient(create_app(Settings()))


def test_health_responde_ok_con_estado_inicial():
    res = _client().get("/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "service": "cleaning-service",
        "curationStatus": "pending",
        "runId": None,
        "dataVersion": None,
        "phase": None,
    }


def test_health_refleja_el_estado_del_coordinador():
    settings = Settings()
    repo = FakeRepository()
    coordinator = CurationCoordinator(
        settings, repo, FakeMcpConnector(FakeMcpSession()), FakeLLM(lambda items: []), FakePublisher()
    )
    coordinator.snapshot = Snapshot("running", "run_1", None, "fase 3: saneamiento de reseñas")
    client = TestClient(create_app(settings, repository=repo, coordinator=coordinator))
    body = client.get("/health").json()
    assert (body["curationStatus"], body["runId"], body["phase"]) == (
        "running",
        "run_1",
        "fase 3: saneamiento de reseñas",
    )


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
