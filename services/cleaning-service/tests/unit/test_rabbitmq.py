import json

from app.clients.rabbitmq import build_catalog_cleaned_envelope


def test_sobre_catalog_cleaned_respeta_contrato():
    message_id, body = build_catalog_cleaned_envelope(
        data_version="run_20261208T101500Z",
        run_id="run_20261208T101500Z",
        started_at="2026-12-08T10:15:00Z",
        finished_at="2026-12-08T10:30:00Z",
        metrics={"movies_quarantined": 691},
        occurred_at="2026-12-08T10:30:01Z",
    )
    assert message_id == "catalog.cleaned:run_20261208T101500Z"
    envelope = json.loads(body)
    assert envelope == {
        "version": 1,
        "type": "catalog.cleaned",
        "occurredAt": "2026-12-08T10:30:01Z",
        "payload": {
            "status": "done",
            "data_version": "run_20261208T101500Z",
            "run_id": "run_20261208T101500Z",
            "started_at": "2026-12-08T10:15:00Z",
            "finished_at": "2026-12-08T10:30:00Z",
            "metrics": {"movies_quarantined": 691},
        },
    }


def test_sobre_es_compatible_con_los_consumidores_actuales():
    """api-gateway (envelope.go) y recommendation-service aceptan `data_version` y `status`."""
    _, body = build_catalog_cleaned_envelope(
        data_version="v1", run_id="v1", started_at=None, finished_at="2026-12-08T10:30:00Z", metrics={}
    )
    payload = json.loads(body)["payload"]
    assert payload["data_version"] == "v1"
    assert payload["status"] == "done"
