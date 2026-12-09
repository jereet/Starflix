from datetime import datetime, timezone
import hashlib
from unittest.mock import AsyncMock, MagicMock

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
import pytest

from app.domains.ops import service
from app.domains.ops.types import (
    AuditAnomalyType,
    AuditCollection,
    AuditEntryStatus,
    AuditLogInput,
    CurationStatus,
    UpdateCurationStateInput,
)


def _mock_db() -> MagicMock:
    db = MagicMock()
    db.system_state = MagicMock()
    db.audit_logs = MagicMock()
    db.translations = MagicMock()
    db.movies_quarantine = MagicMock()
    db.movies = MagicMock()
    db.reviews = MagicMock()
    return db


def test_audit_anomaly_type_has_14_lowercase_values() -> None:
    expected = [
        "duplicate_movie",
        "invalid_year",
        "invalid_runtime",
        "invalid_genres",
        "invalid_imdb_rating",
        "title_whitespace",
        "spam_review",
        "invalid_review_user",
        "invalid_review_rating",
        "duplicate_movie_review",
        "invalid_date",
        "orphan_review",
        "duplicate_vote",
        "llm_rating_inference",
    ]
    members = list(AuditAnomalyType)
    assert len(members) == 14
    assert [m.name for m in members] == expected
    assert [m.value for m in members] == expected
    assert all(m.value == m.value.lower() for m in members)


def test_status_and_collection_enums_are_lowercase() -> None:
    assert [m.value for m in CurationStatus] == ["pending", "running", "done", "degraded"]
    assert [m.value for m in AuditEntryStatus] == [
        "fixed",
        "quarantined",
        "removed",
        "inferred",
        "pending",
    ]
    assert [m.value for m in AuditCollection] == ["movies", "reviews"]


def test_compute_audit_idempotency_key_deterministic_and_explicit() -> None:
    entry = AuditLogInput(
        run_id="run-001",
        anomaly_type=AuditAnomalyType.invalid_year,
        collection=AuditCollection.movies,
        document_id="507f1f77bcf86cd799439011",
        field="year",
        reason="Año fuera de rango",
        status=AuditEntryStatus.fixed,
    )
    expected_raw = "run-001|movies|507f1f77bcf86cd799439011|invalid_year|year"
    expected_hash = hashlib.sha256(expected_raw.encode("utf-8")).hexdigest()

    key1 = service.compute_audit_idempotency_key(entry)
    key2 = service.compute_audit_idempotency_key(entry)
    assert key1 == expected_hash
    assert key1 == key2

    different_field = AuditLogInput(
        run_id="run-001",
        anomaly_type=AuditAnomalyType.invalid_year,
        collection=AuditCollection.movies,
        document_id="507f1f77bcf86cd799439011",
        field="runtime",
        reason="Año fuera de rango",
        status=AuditEntryStatus.fixed,
    )
    assert service.compute_audit_idempotency_key(different_field) != key1

    explicit = AuditLogInput(
        idempotency_key="  custom-key-123  ",
        run_id="run-001",
        anomaly_type=AuditAnomalyType.invalid_year,
        collection=AuditCollection.movies,
        document_id="507f1f77bcf86cd799439011",
        field="year",
        reason="Año fuera de rango",
        status=AuditEntryStatus.fixed,
    )
    assert service.compute_audit_idempotency_key(explicit) == "custom-key-123"


async def test_get_system_state_defaults_when_missing() -> None:
    db = _mock_db()
    db.system_state.find_one = AsyncMock(return_value=None)

    state = await service.get_system_state(db)

    db.system_state.find_one.assert_awaited_once_with({"_id": "global"})
    assert state.curation.status == CurationStatus.pending
    assert state.curation.started_at is None
    assert state.curation.finished_at is None
    assert state.curation.metrics is None
    assert state.data_version is None
    assert state.updated_at is None


async def test_update_curation_state_uses_dot_notation_and_preserves_unset_fields() -> None:
    db = _mock_db()
    now = datetime(2026, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    db.system_state.find_one_and_update = AsyncMock(
        return_value={
            "_id": "global",
            "curation": {
                "status": "running",
                "startedAt": now,
                "finishedAt": None,
                "metrics": {"processed": 100},
            },
            "dataVersion": "v1",
            "updatedAt": now,
        }
    )

    result = await service.update_curation_state(
        db,
        UpdateCurationStateInput(
            status=CurationStatus.running,
            started_at="2026-05-01T12:00:00Z",
            metrics={"processed": 100},
            data_version="v1",
        ),
    )

    assert result.curation.status == CurationStatus.running
    assert result.curation.started_at == "2026-05-01T12:00:00Z"
    assert result.curation.metrics == {"processed": 100}
    assert result.data_version == "v1"

    call_args = db.system_state.find_one_and_update.await_args
    assert call_args.args[0] == {"_id": "global"}
    update_doc = call_args.args[1]
    assert "curation.status" in update_doc["$set"]
    assert "curation.finishedAt" not in update_doc["$set"]
    assert "$setOnInsert" not in update_doc
    assert call_args.kwargs["upsert"] is True
    assert call_args.kwargs["return_document"] == ReturnDocument.AFTER


async def test_ensure_post_curation_indexes_raises_conflict_on_duplicate_key() -> None:
    db = _mock_db()
    db.movies.create_index = AsyncMock(return_value="genres_1")
    db.audit_logs.create_index = AsyncMock(
        side_effect=["anomalyType_1", "runId_1", "createdAt_-1"]
    )
    db.reviews.create_index = AsyncMock(side_effect=DuplicateKeyError("duplicate key"))

    with pytest.raises(Exception) as exc_info:
        await service.ensure_post_curation_indexes(db)

    assert exc_info.value.extensions["code"] == "CONFLICT"
