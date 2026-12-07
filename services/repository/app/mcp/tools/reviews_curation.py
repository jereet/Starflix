"""Herramientas de Repository MCP para diagnóstico y curación de reseñas."""

from typing import Any, Literal

from bson import ObjectId
from pymongo import DeleteOne, UpdateOne

from app.domains.ops.service import insert_audit_logs
from app.domains.ops.types import (
    AuditAnomalyType,
    AuditCollection,
    AuditEntryStatus,
    AuditLlmDetailsInput,
    AuditLogInput,
)
from app.mcp.context import MCPContext, clamp_batch_limit, ensure_batch_limit
from app.mcp.contract_checks import (
    REVIEW_INVALID_DATE_FILTER,
    REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER,
    REVIEW_UNRATED_FILTER,
    is_valid_review_rating,
)
from app.mcp.schemas import (
    ApplyReviewInferencesOutput,
    PurgeExactCommentRule,
    RejectedDecision,
    ReviewInferenceDecision,
    SuspiciousReviewItem,
    SuspiciousReviewsBatchOutput,
    UnratedReviewItem,
    UnratedReviewsBatchOutput,
)
from app.scalars import serialize_extended_json


def _parse_cursor_oid(after_id: str | None) -> ObjectId | None:
    if after_id is None:
        return None
    if not isinstance(after_id, str) or not ObjectId.is_valid(after_id):
        raise ValueError("El cursor 'after_id' debe ser un ObjectId hexadecimal válido.")
    return ObjectId(after_id)


def _doc_comment_text(doc: dict[str, Any]) -> str:
    raw = doc.get("comment")
    if raw is None:
        return ""
    return raw if isinstance(raw, str) else str(raw)


def _extract_movie_oid(raw_movie_id: Any) -> ObjectId | None:
    if isinstance(raw_movie_id, ObjectId):
        return raw_movie_id
    if isinstance(raw_movie_id, str) and ObjectId.is_valid(raw_movie_id):
        return ObjectId(raw_movie_id)
    return None


async def get_suspicious_reviews_batch(
    ctx: MCPContext,
    focus: Literal["suspicious_comments", "invalid_dates"] = "suspicious_comments",
    limit: int = 30,
    after_id: str | None = None,
) -> SuspiciousReviewsBatchOutput:
    """Devuelve un lote paginado por cursor de reseñas sospechosas o con fecha inválida."""
    eff_limit = clamp_batch_limit(limit, ctx.settings, default=30)

    if focus == "suspicious_comments":
        query: dict[str, Any] = dict(REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER)
    elif focus == "invalid_dates":
        query = dict(REVIEW_INVALID_DATE_FILTER)
    else:
        raise ValueError(f"Focus inválido para reseñas sospechosas: {focus!r}")

    cursor_oid = _parse_cursor_oid(after_id)
    if cursor_oid is not None:
        query["_id"] = {"$gt": cursor_oid}

    cursor = (
        ctx.db.reviews.find(
            query,
            {"_id": 1, "user_id": 1, "rating": 1, "comment": 1, "date": 1},
        )
        .sort([("_id", 1)])
        .limit(eff_limit + 1)
    )
    docs = await cursor.to_list(length=eff_limit + 1)

    has_more = len(docs) > eff_limit
    page_docs = docs[:eff_limit]
    next_cursor = str(page_docs[-1]["_id"]) if has_more and page_docs else None

    items = [
        SuspiciousReviewItem(
            id=str(doc["_id"]),
            user_id="" if doc.get("user_id") is None else str(doc.get("user_id")),
            rating=serialize_extended_json(doc.get("rating")),
            comment=_doc_comment_text(doc),
            raw_date=serialize_extended_json(doc.get("date")),
        )
        for doc in page_docs
    ]
    return SuspiciousReviewsBatchOutput(
        focus=focus,
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def get_unrated_reviews_batch(
    ctx: MCPContext,
    limit: int = 25,
    after_id: str | None = None,
) -> UnratedReviewsBatchOutput:
    """Devuelve un lote paginado por cursor de reseñas sin rating con título de película."""
    eff_limit = clamp_batch_limit(limit, ctx.settings, default=25)
    query: dict[str, Any] = dict(REVIEW_UNRATED_FILTER)

    cursor_oid = _parse_cursor_oid(after_id)
    if cursor_oid is not None:
        query["_id"] = {"$gt": cursor_oid}

    cursor = (
        ctx.db.reviews.find(
            query,
            {"_id": 1, "movie_id": 1, "comment": 1},
        )
        .sort([("_id", 1)])
        .limit(eff_limit + 1)
    )
    docs = await cursor.to_list(length=eff_limit + 1)

    has_more = len(docs) > eff_limit
    page_docs = docs[:eff_limit]
    next_cursor = str(page_docs[-1]["_id"]) if has_more and page_docs else None

    movie_oids_by_doc = [_extract_movie_oid(doc.get("movie_id")) for doc in page_docs]
    unique_movie_oids = list(
        dict.fromkeys(oid for oid in movie_oids_by_doc if oid is not None)
    )

    movie_titles: dict[ObjectId, str | None] = {}
    if unique_movie_oids:
        movies_cursor = ctx.db.movies.find(
            {"_id": {"$in": unique_movie_oids}},
            {"_id": 1, "title": 1},
        )
        movie_docs = await movies_cursor.to_list(length=len(unique_movie_oids))
        for movie_doc in movie_docs:
            title = movie_doc.get("title")
            movie_titles[movie_doc["_id"]] = str(title) if title is not None else None

    items = [
        UnratedReviewItem(
            id=str(doc["_id"]),
            movie_title=movie_titles.get(movie_oid) if movie_oid is not None else None,
            comment=_doc_comment_text(doc),
        )
        for doc, movie_oid in zip(page_docs, movie_oids_by_doc)
    ]
    return UnratedReviewsBatchOutput(
        items=items,
        next_cursor=next_cursor,
        has_more=has_more,
    )


def _collect_valid_review_oids(decisions: list[ReviewInferenceDecision]) -> list[ObjectId]:
    valid_oids: list[ObjectId] = []
    seen_oids: set[ObjectId] = set()
    for decision in decisions:
        if isinstance(decision.review_id, str) and ObjectId.is_valid(decision.review_id):
            oid = ObjectId(decision.review_id)
            if oid not in seen_oids:
                seen_oids.add(oid)
                valid_oids.append(oid)
    return valid_oids


async def apply_review_inferences(
    ctx: MCPContext,
    run_id: str,
    model: str,
    decisions: list[ReviewInferenceDecision],
    purge_exact_comments: list[PurgeExactCommentRule] | None = None,
) -> ApplyReviewInferencesOutput:
    """Aplica inferencias de rating, remociones y purgas por comentario exacto con auditoría."""
    ensure_batch_limit(len(decisions), ctx.settings, "lote de decisiones de reseñas")
    if purge_exact_comments is not None:
        ensure_batch_limit(len(purge_exact_comments), ctx.settings, "lote de reglas de purga")

    valid_oids = _collect_valid_review_oids(decisions)
    reviews_by_id: dict[ObjectId, dict[str, Any]] = {}
    if valid_oids:
        cursor = ctx.db.reviews.find(
            {"_id": {"$in": valid_oids}},
            {"_id": 1, "rating": 1, "comment": 1},
        )
        docs = await cursor.to_list(length=len(valid_oids))
        reviews_by_id = {doc["_id"]: doc for doc in docs}

    ops: list[UpdateOne | DeleteOne] = []
    audit_logs: list[AuditLogInput] = []
    rejected: list[RejectedDecision] = []
    seen_decision_keys: set[str] = set()
    removed_oids: set[ObjectId] = set()
    inferred_count = 0
    removed_count = 0
    purged_by_comment_count = 0

    for decision in decisions:
        is_valid_oid = isinstance(decision.review_id, str) and ObjectId.is_valid(decision.review_id)
        dedup_key = str(ObjectId(decision.review_id)) if is_valid_oid else str(decision.review_id)
        if dedup_key in seen_decision_keys:
            continue
        seen_decision_keys.add(dedup_key)

        if not is_valid_oid:
            rejected.append(
                RejectedDecision(item_id=decision.review_id, reason="invalid_review_id")
            )
            continue

        oid = ObjectId(decision.review_id)
        doc = reviews_by_id.get(oid)
        if doc is None:
            rejected.append(
                RejectedDecision(item_id=decision.review_id, reason="review_not_found")
            )
            continue

        source_comment = _doc_comment_text(doc)

        if decision.action == "infer_rating":
            if is_valid_review_rating(doc.get("rating")):
                rejected.append(
                    RejectedDecision(item_id=decision.review_id, reason="already_rated")
                )
                continue
            if not is_valid_review_rating(decision.rating):
                rejected.append(
                    RejectedDecision(item_id=decision.review_id, reason="invalid_rating_range")
                )
                continue

            inferred_rating = int(decision.rating)
            ops.append(UpdateOne({"_id": oid}, {"$set": {"rating": inferred_rating}}))
            audit_logs.append(
                AuditLogInput(
                    run_id=run_id,
                    anomaly_type=AuditAnomalyType.llm_rating_inference,
                    collection=AuditCollection.reviews,
                    document_id=str(oid),
                    document_label=None,
                    field="rating",
                    before=serialize_extended_json(doc.get("rating")),
                    after=inferred_rating,
                    reason=decision.justification,
                    llm=AuditLlmDetailsInput(
                        model=model,
                        justification=decision.justification,
                        confidence=decision.confidence,
                        source_comment=source_comment,
                    ),
                    status=AuditEntryStatus.inferred,
                )
            )
            inferred_count += 1
        elif decision.action == "remove_review":
            anomaly_type = AuditAnomalyType(decision.anomaly_type or "spam_review")
            field = "comment" if anomaly_type == AuditAnomalyType.spam_review else "rating"
            before_raw = (
                doc.get("comment")
                if anomaly_type == AuditAnomalyType.spam_review
                else doc.get("rating")
            )
            ops.append(DeleteOne({"_id": oid}))
            audit_logs.append(
                AuditLogInput(
                    run_id=run_id,
                    anomaly_type=anomaly_type,
                    collection=AuditCollection.reviews,
                    document_id=str(oid),
                    document_label=None,
                    field=field,
                    before=serialize_extended_json(before_raw),
                    after=None,
                    reason=decision.justification,
                    llm=AuditLlmDetailsInput(
                        model=model,
                        justification=decision.justification,
                        confidence=decision.confidence,
                        source_comment=source_comment,
                    ),
                    status=AuditEntryStatus.removed,
                )
            )
            removed_oids.add(oid)
            removed_count += 1

    if purge_exact_comments:
        for rule in purge_exact_comments:
            purge_cursor = ctx.db.reviews.find(
                {"source": {"$ne": "user"}, "comment": rule.raw_comment},
                {"_id": 1, "comment": 1},
            )
            matched_docs = await purge_cursor.to_list(length=None)
            for doc in matched_docs:
                oid = doc["_id"]
                if oid in removed_oids:
                    continue
                removed_oids.add(oid)
                ops.append(DeleteOne({"_id": oid}))
                audit_logs.append(
                    AuditLogInput(
                        run_id=run_id,
                        anomaly_type=AuditAnomalyType.spam_review,
                        collection=AuditCollection.reviews,
                        document_id=str(oid),
                        document_label=None,
                        field="comment",
                        before=serialize_extended_json(doc.get("comment")),
                        after=None,
                        reason=rule.reason,
                        llm=AuditLlmDetailsInput(
                            model=model,
                            justification=rule.reason,
                            confidence=None,
                            source_comment=_doc_comment_text(doc),
                        ),
                        status=AuditEntryStatus.removed,
                    )
                )
                purged_by_comment_count += 1

    if ops:
        await ctx.db.reviews.bulk_write(ops, ordered=False)

    audit_logs_written = 0
    if audit_logs:
        chunk_size = max(1, ctx.settings.max_bulk_size)
        for start in range(0, len(audit_logs), chunk_size):
            chunk = audit_logs[start : start + chunk_size]
            await insert_audit_logs(ctx.db, ctx.settings, chunk)
            audit_logs_written += len(chunk)

    return ApplyReviewInferencesOutput(
        inferred_count=inferred_count,
        removed_count=removed_count,
        purged_by_comment_count=purged_by_comment_count,
        audit_logs_written=audit_logs_written,
        rejected=rejected,
    )
