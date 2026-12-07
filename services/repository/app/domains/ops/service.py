from datetime import datetime, timezone
import hashlib
from typing import Any

from pymongo import ReplaceOne, ReturnDocument
from pymongo.errors import DuplicateKeyError
import strawberry

from app.config import Settings
from app.db import DatabaseManager
from app.domains.ops.types import (
    AuditAnomalyCount,
    AuditAnomalyType,
    AuditCollection,
    AuditEntry,
    AuditEntryPage,
    AuditEntryStatus,
    AuditLlmDetails,
    AuditLogInput,
    AuditSummary,
    CurationStatus,
    IndexSetupResult,
    RecommendationsStatus,
    SystemCurationState,
    SystemRecommendationsState,
    SystemState,
    TranslationEntry,
    TranslationInput,
    UpdateCurationStateInput,
    UpdateRecommendationsStateInput,
)
from app.errors import bad_user_input, conflict, raise_mongo_error
from app.pagination import (
    BulkWriteResult,
    RawDocument,
    RawDocumentPage,
    build_page_meta,
    validate_bulk_size,
    validate_offset,
)
from app.scalars import parse_iso_datetime, to_iso_utc

SYSTEM_STATE_DOC_ID = "global"


def _format_datetime(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return to_iso_utc(value)
    if isinstance(value, str):
        return value
    return str(value)


def _default_system_state() -> SystemState:
    return SystemState(
        curation=SystemCurationState(
            status=CurationStatus.pending,
            started_at=None,
            finished_at=None,
            metrics=None,
        ),
        recommendations=SystemRecommendationsState(
            status=RecommendationsStatus.pending,
            indexed_at=None,
            version=None,
        ),
        data_version=None,
        updated_at=None,
    )


def _doc_to_system_state(doc: dict[str, Any] | None) -> SystemState:
    if doc is None:
        return _default_system_state()

    curation_raw = doc.get("curation") or {}
    recommendations_raw = doc.get("recommendations") or {}

    return SystemState(
        curation=SystemCurationState(
            status=CurationStatus(curation_raw.get("status", CurationStatus.pending.value)),
            started_at=_format_datetime(curation_raw.get("startedAt")),
            finished_at=_format_datetime(curation_raw.get("finishedAt")),
            metrics=curation_raw.get("metrics"),
        ),
        recommendations=SystemRecommendationsState(
            status=RecommendationsStatus(
                recommendations_raw.get("status", RecommendationsStatus.pending.value)
            ),
            indexed_at=_format_datetime(recommendations_raw.get("indexedAt")),
            version=recommendations_raw.get("version"),
        ),
        data_version=doc.get("dataVersion"),
        updated_at=_format_datetime(doc.get("updatedAt")),
    )


def compute_audit_idempotency_key(entry: AuditLogInput) -> str:
    """Genera una clave _id determinista para escrituras idempotentes en audit_logs."""
    if entry.idempotency_key is not None and entry.idempotency_key.strip():
        return entry.idempotency_key.strip()
    raw_key = (
        f"{entry.run_id}|{entry.collection.value}|{entry.document_id}"
        f"|{entry.anomaly_type.value}|{entry.field}"
    )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _doc_to_audit_entry(doc: dict[str, Any]) -> AuditEntry:
    llm_raw = doc.get("llm")
    llm_details: AuditLlmDetails | None = None
    if isinstance(llm_raw, dict):
        llm_details = AuditLlmDetails(
            model=str(llm_raw.get("model", "")),
            justification=str(llm_raw.get("justification", "")),
            confidence=llm_raw.get("confidence"),
            source_comment=llm_raw.get("sourceComment"),
        )

    return AuditEntry(
        id=strawberry.ID(str(doc["_id"])),
        run_id=str(doc.get("runId", "")),
        anomaly_type=AuditAnomalyType(doc["anomalyType"]),
        collection=AuditCollection(doc["collection"]),
        document_id=str(doc.get("documentId", "")),
        document_label=doc.get("documentLabel"),
        field=str(doc.get("field", "")),
        before=doc.get("before"),
        after=doc.get("after"),
        reason=str(doc.get("reason", "")),
        llm=llm_details,
        status=AuditEntryStatus(doc["status"]),
        created_at=_format_datetime(doc.get("createdAt")) or "",
    )


def _doc_to_translation_entry(doc: dict[str, Any]) -> TranslationEntry:
    return TranslationEntry(
        id=strawberry.ID(str(doc["_id"])),
        source_hash=str(doc.get("sourceHash", "")),
        language=str(doc.get("language", "")),
        translated=str(doc.get("translated", "")),
        model=str(doc.get("model", "")),
        created_at=_format_datetime(doc.get("createdAt")) or "",
    )


async def get_system_state(db: DatabaseManager) -> SystemState:
    try:
        doc = await db.system_state.find_one({"_id": SYSTEM_STATE_DOC_ID})
        return _doc_to_system_state(doc)
    except Exception as exc:
        raise_mongo_error(exc)


async def update_curation_state(
    db: DatabaseManager,
    data: UpdateCurationStateInput,
) -> SystemState:
    try:
        now = datetime.now(timezone.utc)
        set_fields: dict[str, Any] = {
            "curation.status": data.status.value,
            "updatedAt": now,
        }
        if data.started_at is not strawberry.UNSET:
            set_fields["curation.startedAt"] = (
                parse_iso_datetime(data.started_at, "startedAt")
                if data.started_at is not None
                else None
            )
        if data.finished_at is not strawberry.UNSET:
            set_fields["curation.finishedAt"] = (
                parse_iso_datetime(data.finished_at, "finishedAt")
                if data.finished_at is not None
                else None
            )
        if data.metrics is not strawberry.UNSET:
            set_fields["curation.metrics"] = data.metrics
        if data.data_version is not strawberry.UNSET:
            set_fields["dataVersion"] = data.data_version

        doc = await db.system_state.find_one_and_update(
            {"_id": SYSTEM_STATE_DOC_ID},
            {
                "$set": set_fields,
                "$setOnInsert": {
                    "recommendations": {
                        "status": RecommendationsStatus.pending.value,
                        "indexedAt": None,
                        "version": None,
                    }
                },
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return _doc_to_system_state(doc)
    except Exception as exc:
        raise_mongo_error(exc)


async def update_recommendations_state(
    db: DatabaseManager,
    data: UpdateRecommendationsStateInput,
) -> SystemState:
    try:
        now = datetime.now(timezone.utc)
        set_fields: dict[str, Any] = {
            "recommendations.status": data.status.value,
            "updatedAt": now,
        }
        if data.indexed_at is not strawberry.UNSET:
            set_fields["recommendations.indexedAt"] = (
                parse_iso_datetime(data.indexed_at, "indexedAt")
                if data.indexed_at is not None
                else None
            )
        if data.version is not strawberry.UNSET:
            set_fields["recommendations.version"] = data.version

        doc = await db.system_state.find_one_and_update(
            {"_id": SYSTEM_STATE_DOC_ID},
            {
                "$set": set_fields,
                "$setOnInsert": {
                    "curation": {
                        "status": CurationStatus.pending.value,
                        "startedAt": None,
                        "finishedAt": None,
                        "metrics": None,
                    },
                    "dataVersion": None,
                },
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return _doc_to_system_state(doc)
    except Exception as exc:
        raise_mongo_error(exc)


async def get_audit_summary(
    db: DatabaseManager,
    run_id: str | None = None,
) -> AuditSummary:
    try:
        cleaned_run_id = run_id.strip() if run_id is not None else None
        match_filter: dict[str, Any] = {}
        if cleaned_run_id:
            match_filter["runId"] = cleaned_run_id

        pipeline: list[dict[str, Any]] = []
        if match_filter:
            pipeline.append({"$match": match_filter})
        pipeline.append(
            {
                "$facet": {
                    "byType": [
                        {"$group": {"_id": "$anomalyType", "count": {"$sum": 1}}},
                    ],
                    "latest": [
                        {"$sort": {"createdAt": -1, "_id": -1}},
                        {"$limit": 1},
                        {"$project": {"runId": 1, "createdAt": 1}},
                    ],
                }
            }
        )

        cursor = await db.audit_logs.aggregate(pipeline)
        results = await cursor.to_list(length=1)
        facet_res = results[0] if results else {"byType": [], "latest": []}

        by_type_map: dict[str, int] = {
            anomaly.value: 0 for anomaly in AuditAnomalyType
        }
        total_records = 0
        for row in facet_res.get("byType", []):
            key = row.get("_id")
            count = int(row.get("count", 0))
            total_records += count
            if key in by_type_map:
                by_type_map[key] += count

        counts = [
            AuditAnomalyCount(anomaly_type=anomaly, count=by_type_map[anomaly.value])
            for anomaly in AuditAnomalyType
        ]

        latest_docs = facet_res.get("latest", [])
        latest_doc = latest_docs[0] if latest_docs else None
        effective_run_id = (
            cleaned_run_id
            if cleaned_run_id
            else (latest_doc.get("runId") if latest_doc else None)
        )
        updated_at = (
            _format_datetime(latest_doc.get("createdAt")) if latest_doc else None
        )

        system_state = await get_system_state(db)
        return AuditSummary(
            run_id=effective_run_id,
            curation_status=system_state.curation.status,
            total_records=total_records,
            counts=counts,
            by_type=by_type_map,
            updated_at=updated_at,
        )
    except Exception as exc:
        raise_mongo_error(exc)


async def list_audit_entries(
    db: DatabaseManager,
    settings: Settings,
    anomaly_type: AuditAnomalyType | None = None,
    run_id: str | None = None,
    page: int = 1,
    limit: int = 20,
) -> AuditEntryPage:
    validate_offset(page, limit, settings.max_page_limit)
    try:
        query_filter: dict[str, Any] = {}
        if anomaly_type is not None:
            query_filter["anomalyType"] = anomaly_type.value
        if run_id is not None and run_id.strip():
            query_filter["runId"] = run_id.strip()

        total = await db.audit_logs.count_documents(query_filter)
        skip = (page - 1) * limit
        cursor = (
            db.audit_logs.find(query_filter)
            .sort([("createdAt", -1), ("_id", -1)])
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        items = [_doc_to_audit_entry(doc) for doc in docs]
        return AuditEntryPage(items=items, **build_page_meta(total, page, limit))
    except Exception as exc:
        raise_mongo_error(exc)


async def insert_audit_logs(
    db: DatabaseManager,
    settings: Settings,
    entries: list[AuditLogInput],
) -> BulkWriteResult:
    validate_bulk_size(len(entries), settings.max_bulk_size)
    if not entries:
        return BulkWriteResult(
            matched_count=0,
            modified_count=0,
            upserted_count=0,
            deleted_count=0,
        )

    try:
        now = datetime.now(timezone.utc)
        operations: list[ReplaceOne[dict[str, Any]]] = []
        for entry in entries:
            doc_id = compute_audit_idempotency_key(entry)
            created_at = (
                parse_iso_datetime(entry.created_at, "createdAt")
                if entry.created_at is not None
                else now
            )
            llm_doc: dict[str, Any] | None = None
            if entry.llm is not None:
                llm_doc = {
                    "model": entry.llm.model,
                    "justification": entry.llm.justification,
                    "confidence": entry.llm.confidence,
                    "sourceComment": entry.llm.source_comment,
                }
            doc: dict[str, Any] = {
                "_id": doc_id,
                "runId": entry.run_id,
                "anomalyType": entry.anomaly_type.value,
                "collection": entry.collection.value,
                "documentId": entry.document_id,
                "documentLabel": entry.document_label,
                "field": entry.field,
                "before": entry.before,
                "after": entry.after,
                "reason": entry.reason,
                "llm": llm_doc,
                "status": entry.status.value,
                "createdAt": created_at,
            }
            operations.append(ReplaceOne({"_id": doc_id}, doc, upsert=True))

        result = await db.audit_logs.bulk_write(operations, ordered=False)
        return BulkWriteResult(
            matched_count=result.matched_count,
            modified_count=result.modified_count,
            upserted_count=result.upserted_count,
            deleted_count=result.deleted_count,
        )
    except Exception as exc:
        raise_mongo_error(exc)


async def list_quarantined_movies(
    db: DatabaseManager,
    settings: Settings,
    page: int = 1,
    limit: int = 20,
) -> RawDocumentPage:
    validate_offset(page, limit, settings.max_page_limit)
    try:
        total = await db.movies_quarantine.count_documents({})
        skip = (page - 1) * limit
        cursor = (
            db.movies_quarantine.find({})
            .sort([("_id", 1)])
            .skip(skip)
            .limit(limit)
        )
        docs = await cursor.to_list(length=limit)
        items = [
            RawDocument(id=strawberry.ID(str(doc["_id"])), raw=doc) for doc in docs
        ]
        return RawDocumentPage(items=items, **build_page_meta(total, page, limit))
    except Exception as exc:
        raise_mongo_error(exc)


async def get_translations(
    db: DatabaseManager,
    settings: Settings,
    ids: list[strawberry.ID],
) -> list[TranslationEntry]:
    validate_bulk_size(len(ids), settings.max_bulk_size)
    if not ids:
        return []
    try:
        str_ids = [str(item_id) for item_id in ids]
        cursor = db.translations.find({"_id": {"$in": str_ids}})
        docs = await cursor.to_list(length=len(str_ids))
        return [_doc_to_translation_entry(doc) for doc in docs]
    except Exception as exc:
        raise_mongo_error(exc)


async def save_translations(
    db: DatabaseManager,
    settings: Settings,
    entries: list[TranslationInput],
) -> BulkWriteResult:
    validate_bulk_size(len(entries), settings.max_bulk_size)
    if not entries:
        return BulkWriteResult(
            matched_count=0,
            modified_count=0,
            upserted_count=0,
            deleted_count=0,
        )

    try:
        now = datetime.now(timezone.utc)
        operations: list[ReplaceOne[dict[str, Any]]] = []
        for entry in entries:
            doc_id = str(entry.id).strip()
            if not doc_id:
                raise bad_user_input("El campo 'id' de la traducción no puede estar vacío.")
            doc: dict[str, Any] = {
                "_id": doc_id,
                "sourceHash": entry.source_hash,
                "language": entry.language,
                "translated": entry.translated,
                "model": entry.model,
                "createdAt": now,
            }
            operations.append(ReplaceOne({"_id": doc_id}, doc, upsert=True))

        result = await db.translations.bulk_write(operations, ordered=False)
        return BulkWriteResult(
            matched_count=result.matched_count,
            modified_count=result.modified_count,
            upserted_count=result.upserted_count,
            deleted_count=result.deleted_count,
        )
    except Exception as exc:
        raise_mongo_error(exc)


async def ensure_post_curation_indexes(db: DatabaseManager) -> IndexSetupResult:
    try:
        created_indexes: list[str] = []

        movies_genres_idx = await db.movies.create_index([("genres", 1)])
        created_indexes.append(f"movies.{movies_genres_idx}")

        audit_anomaly_idx = await db.audit_logs.create_index([("anomalyType", 1)])
        created_indexes.append(f"audit_logs.{audit_anomaly_idx}")

        audit_run_idx = await db.audit_logs.create_index([("runId", 1)])
        created_indexes.append(f"audit_logs.{audit_run_idx}")

        audit_created_idx = await db.audit_logs.create_index([("createdAt", -1)])
        created_indexes.append(f"audit_logs.{audit_created_idx}")

        try:
            reviews_unique_idx = await db.reviews.create_index(
                [("user_id", 1), ("movie_id", 1)],
                unique=True,
            )
        except DuplicateKeyError as exc:
            raise conflict(
                "No se puede crear el índice único (user_id, movie_id) en reviews "
                "porque existen pares duplicados sin consolidar."
            ) from exc
        created_indexes.append(f"reviews.{reviews_unique_idx}")

        return IndexSetupResult(created_indexes=created_indexes)
    except Exception as exc:
        raise_mongo_error(exc)
