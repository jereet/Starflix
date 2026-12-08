from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pymongo import DeleteOne, UpdateOne
import pytest

from app.config import Settings
from app.mcp.context import MCPContext
from app.mcp.contract_checks import (
    REVIEW_INVALID_DATE_FILTER,
    REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER,
)
from app.mcp.schemas import PurgeExactCommentRule, ReviewInferenceDecision
from app.scalars import serialize_extended_json
from app.mcp.tools.reviews_curation import (
    apply_review_inferences,
    get_suspicious_reviews_batch,
    get_unrated_reviews_batch,
)


class _FakeCursor:
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = docs

    def sort(self, *_args: Any, **_kwargs: Any) -> "_FakeCursor":
        return self

    def limit(self, *_args: Any, **_kwargs: Any) -> "_FakeCursor":
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        if length is None:
            return list(self._docs)
        return list(self._docs[:length])


def _make_ctx(**settings_overrides: Any) -> MCPContext:
    settings = Settings(**settings_overrides)
    db = MagicMock()
    db.reviews = MagicMock()
    db.movies = MagicMock()
    db.audit_logs = MagicMock()
    db.reviews.bulk_write = AsyncMock()
    db.audit_logs.bulk_write = AsyncMock(
        return_value=MagicMock(
            matched_count=0,
            modified_count=0,
            upserted_count=0,
            deleted_count=0,
        )
    )
    return MCPContext(db=db, settings=settings)


async def test_apply_review_inferences_rejects_invalid_ratings_without_aborting_valid_batch() -> None:
    ctx = _make_ctx()
    oid_zero = ObjectId("65a1b2c3d4e5f60718293a01")
    oid_six = ObjectId("65a1b2c3d4e5f60718293a02")
    oid_bool = ObjectId("65a1b2c3d4e5f60718293a03")
    oid_str = ObjectId("65a1b2c3d4e5f60718293a04")
    oid_valid = ObjectId("65a1b2c3d4e5f60718293a05")

    docs = [
        {"_id": oid_zero, "rating": None, "comment": "Sin puntaje"},
        {"_id": oid_six, "rating": None, "comment": "Muy buena"},
        {"_id": oid_bool, "rating": None, "comment": "Aceptable"},
        {"_id": oid_str, "rating": None, "comment": "Recomendada"},
        {"_id": oid_valid, "rating": None, "comment": "Excelente dirección"},
    ]
    ctx.db.reviews.find = MagicMock(return_value=_FakeCursor(docs))

    decisions = [
        ReviewInferenceDecision(
            review_id=str(oid_zero),
            action="infer_rating",
            rating=0,
            justification="Valor 0 inválido",
        ),
        ReviewInferenceDecision(
            review_id=str(oid_six),
            action="infer_rating",
            rating=6,
            justification="Valor 6 inválido",
        ),
        ReviewInferenceDecision(
            review_id=str(oid_bool),
            action="infer_rating",
            rating=True,
            justification="Booleano inválido",
        ),
        ReviewInferenceDecision(
            review_id=str(oid_str),
            action="infer_rating",
            rating="4",
            justification="String inválido",
        ),
        ReviewInferenceDecision(
            review_id=str(oid_valid),
            action="infer_rating",
            rating=5,
            justification="Elogio claro",
            confidence=0.92,
        ),
    ]

    result = await apply_review_inferences(
        ctx=ctx,
        run_id="run-100",
        model="gemini-test",
        decisions=decisions,
    )

    assert result.inferred_count == 1
    assert result.removed_count == 0
    assert result.purged_by_comment_count == 0
    assert result.audit_logs_written == 1
    assert [(r.item_id, r.reason) for r in result.rejected] == [
        (str(oid_zero), "invalid_rating_range"),
        (str(oid_six), "invalid_rating_range"),
        (str(oid_bool), "invalid_rating_range"),
        (str(oid_str), "invalid_rating_range"),
    ]

    ctx.db.reviews.bulk_write.assert_awaited_once()
    ops = ctx.db.reviews.bulk_write.await_args.args[0]
    assert ops == [UpdateOne({"_id": oid_valid}, {"$set": {"rating": 5}})]
    assert ctx.db.reviews.bulk_write.await_args.kwargs["ordered"] is False

    ctx.db.audit_logs.bulk_write.assert_awaited_once()
    audit_ops = ctx.db.audit_logs.bulk_write.await_args.args[0]
    assert len(audit_ops) == 1
    audit_doc = audit_ops[0]._doc
    assert audit_doc["status"] == "inferred"
    assert audit_doc["anomalyType"] == "llm_rating_inference"
    assert audit_doc["field"] == "rating"
    assert audit_doc["before"] is None
    assert audit_doc["after"] == 5
    assert audit_doc["llm"]["sourceComment"] == "Excelente dirección"


async def test_apply_review_inferences_rejects_already_rated_without_modifying_mongo() -> None:
    ctx = _make_ctx()
    oid_rated = ObjectId("65a1b2c3d4e5f60718293b01")
    ctx.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [{"_id": oid_rated, "rating": 3, "comment": "Estuvo bien"}]
        )
    )

    result = await apply_review_inferences(
        ctx=ctx,
        run_id="run-101",
        model="gemini-test",
        decisions=[
            ReviewInferenceDecision(
                review_id=str(oid_rated),
                action="infer_rating",
                rating=5,
                justification="Intento de sobreescritura",
            )
        ],
    )

    assert result.inferred_count == 0
    assert result.audit_logs_written == 0
    assert [(r.item_id, r.reason) for r in result.rejected] == [
        (str(oid_rated), "already_rated")
    ]
    ctx.db.reviews.bulk_write.assert_not_called()
    ctx.db.audit_logs.bulk_write.assert_not_called()


async def test_apply_review_inferences_handles_invalid_missing_and_duplicate_ids() -> None:
    ctx = _make_ctx()
    oid_missing = ObjectId("65a1b2c3d4e5f60718293c01")
    oid_valid = ObjectId("65a1b2c3d4e5f60718293c02")
    ctx.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [{"_id": oid_valid, "rating": None, "comment": "Me gustó mucho"}]
        )
    )

    result = await apply_review_inferences(
        ctx=ctx,
        run_id="run-102",
        model="gemini-test",
        decisions=[
            ReviewInferenceDecision(
                review_id="no-es-objectid",
                action="infer_rating",
                rating=4,
                justification="ID inválido",
            ),
            ReviewInferenceDecision(
                review_id=str(oid_missing),
                action="infer_rating",
                rating=4,
                justification="No existe",
            ),
            ReviewInferenceDecision(
                review_id=str(oid_valid),
                action="infer_rating",
                rating=4,
                justification="Primera vez",
            ),
            ReviewInferenceDecision(
                review_id=str(oid_valid),
                action="infer_rating",
                rating=5,
                justification="Duplicado en lote",
            ),
        ],
    )

    assert result.inferred_count == 1
    assert result.audit_logs_written == 1
    assert [(r.item_id, r.reason) for r in result.rejected] == [
        ("no-es-objectid", "invalid_review_id"),
        (str(oid_missing), "review_not_found"),
    ]
    ops = ctx.db.reviews.bulk_write.await_args.args[0]
    assert ops == [UpdateOne({"_id": oid_valid}, {"$set": {"rating": 4}})]


async def test_apply_review_inferences_remove_review_deletes_and_audits_real_source_comment() -> None:
    ctx = _make_ctx()
    oid_spam = ObjectId("65a1b2c3d4e5f60718293d01")
    real_comment = "aaaaabbbbbccccc!!!"
    ctx.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [{"_id": oid_spam, "rating": 1, "comment": real_comment}]
        )
    )

    result = await apply_review_inferences(
        ctx=ctx,
        run_id="run-103",
        model="gemini-test",
        decisions=[
            ReviewInferenceDecision(
                review_id=str(oid_spam),
                action="remove_review",
                anomaly_type="spam_review",
                justification="Ruido sin contenido semántico",
                confidence=0.98,
            )
        ],
    )

    assert result.removed_count == 1
    assert result.audit_logs_written == 1
    assert result.rejected == []

    ops = ctx.db.reviews.bulk_write.await_args.args[0]
    assert ops == [DeleteOne({"_id": oid_spam})]

    audit_ops = ctx.db.audit_logs.bulk_write.await_args.args[0]
    audit_doc = audit_ops[0]._doc
    assert audit_doc["status"] == "removed"
    assert audit_doc["anomalyType"] == "spam_review"
    assert audit_doc["collection"] == "reviews"
    assert audit_doc["documentId"] == str(oid_spam)
    assert audit_doc["field"] == "comment"
    assert audit_doc["before"] == real_comment
    assert audit_doc["after"] is None
    assert audit_doc["llm"]["sourceComment"] == real_comment


async def test_apply_review_inferences_purge_exact_comments_never_touches_user_source() -> None:
    ctx = _make_ctx()
    oid_decision_deleted = ObjectId("65a1b2c3d4e5f60718293e01")
    oid_purged_1 = ObjectId("65a1b2c3d4e5f60718293e02")
    oid_purged_2 = ObjectId("65a1b2c3d4e5f60718293e03")

    ctx.db.reviews.find = MagicMock(
        side_effect=[
            _FakeCursor([{"_id": oid_decision_deleted, "rating": None, "comment": "spam"}]),
            _FakeCursor(
                [
                    {"_id": oid_decision_deleted, "comment": "spam"},
                    {"_id": oid_purged_1, "comment": "spam"},
                    {"_id": oid_purged_2, "comment": "spam"},
                ]
            ),
        ]
    )

    result = await apply_review_inferences(
        ctx=ctx,
        run_id="run-104",
        model="gemini-test",
        decisions=[
            ReviewInferenceDecision(
                review_id=str(oid_decision_deleted),
                action="remove_review",
                justification="Spam individual",
            )
        ],
        purge_exact_comments=[
            PurgeExactCommentRule(
                raw_comment="spam",
                reason="Comentario repetido de bot",
            )
        ],
    )

    assert result.removed_count == 1
    assert result.purged_by_comment_count == 2
    assert result.audit_logs_written == 3

    assert ctx.db.reviews.find.call_count == 2
    purge_call = ctx.db.reviews.find.call_args_list[1]
    assert purge_call.args[0] == {"source": {"$ne": "user"}, "comment": "spam"}
    assert purge_call.args[1] == {"_id": 1, "comment": 1}

    ops = ctx.db.reviews.bulk_write.await_args.args[0]
    assert ops == [
        DeleteOne({"_id": oid_decision_deleted}),
        DeleteOne({"_id": oid_purged_1}),
        DeleteOne({"_id": oid_purged_2}),
    ]

    audit_ops = ctx.db.audit_logs.bulk_write.await_args.args[0]
    assert len(audit_ops) == 3
    for audit_op in audit_ops[1:]:
        audit_doc = audit_op._doc
        assert audit_doc["status"] == "removed"
        assert audit_doc["anomalyType"] == "spam_review"
        assert audit_doc["field"] == "comment"
        assert audit_doc["before"] == "spam"
        assert audit_doc["after"] is None
        assert audit_doc["llm"]["sourceComment"] == "spam"
        assert audit_doc["llm"]["confidence"] is None


async def test_apply_review_inferences_chunks_audit_logs_and_validates_batch_limits() -> None:
    ctx = _make_ctx(mcp_max_batch_size=2, max_bulk_size=2)
    with pytest.raises(ValueError):
        await apply_review_inferences(
            ctx=ctx,
            run_id="run-105",
            model="gemini-test",
            decisions=[
                ReviewInferenceDecision(
                    review_id=str(ObjectId()),
                    action="infer_rating",
                    rating=4,
                    justification="1",
                ),
                ReviewInferenceDecision(
                    review_id=str(ObjectId()),
                    action="infer_rating",
                    rating=4,
                    justification="2",
                ),
                ReviewInferenceDecision(
                    review_id=str(ObjectId()),
                    action="infer_rating",
                    rating=4,
                    justification="3",
                ),
            ],
        )

    ctx_chunk = _make_ctx(mcp_max_batch_size=10, max_bulk_size=2)
    oids = [ObjectId() for _ in range(3)]
    ctx_chunk.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [{"_id": oid, "rating": None, "comment": f"buena {i}"} for i, oid in enumerate(oids)]
        )
    )
    decisions = [
        ReviewInferenceDecision(
            review_id=str(oid),
            action="infer_rating",
            rating=4,
            justification="Positiva",
        )
        for oid in oids
    ]

    result = await apply_review_inferences(
        ctx=ctx_chunk,
        run_id="run-106",
        model="gemini-test",
        decisions=decisions,
    )
    assert result.inferred_count == 3
    assert result.audit_logs_written == 3
    assert ctx_chunk.db.audit_logs.bulk_write.await_count == 2


async def test_get_suspicious_reviews_batch_applies_filters_cursor_and_extended_json() -> None:
    ctx = _make_ctx(mcp_max_batch_size=50)
    oid_1 = ObjectId("65a1b2c3d4e5f60718293f01")
    oid_2 = ObjectId("65a1b2c3d4e5f60718293f02")
    after_oid = ObjectId("65a1b2c3d4e5f60718293f00")
    dt = datetime(2025, 1, 15, 10, 30, 0, tzinfo=timezone.utc)

    ctx.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [
                {
                    "_id": oid_1,
                    "user_id": "usr_0001",
                    "rating": 5,
                    "comment": "??",
                    "date": dt,
                },
                {
                    "_id": oid_2,
                    "user_id": "usr_0002",
                    "rating": None,
                    "comment": "x",
                    "date": "ayer",
                },
            ]
        )
    )

    batch = await get_suspicious_reviews_batch(
        ctx=ctx,
        focus="suspicious_comments",
        limit=1,
        after_id=str(after_oid),
    )

    expected_filter = dict(REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER)
    expected_filter["_id"] = {"$gt": after_oid}
    ctx.db.reviews.find.assert_called_once_with(
        expected_filter,
        {"_id": 1, "user_id": 1, "rating": 1, "comment": 1, "date": 1},
    )
    assert batch.has_more is True
    assert batch.next_cursor == str(oid_1)
    assert len(batch.items) == 1
    assert batch.items[0].id == str(oid_1)
    assert batch.items[0].raw_date == serialize_extended_json(dt)
    assert "$date" in batch.items[0].raw_date

    ctx.db.reviews.find = MagicMock(return_value=_FakeCursor([]))
    batch_dates = await get_suspicious_reviews_batch(ctx=ctx, focus="invalid_dates", limit=10)
    ctx.db.reviews.find.assert_called_once_with(
        dict(REVIEW_INVALID_DATE_FILTER),
        {"_id": 1, "user_id": 1, "rating": 1, "comment": 1, "date": 1},
    )
    assert batch_dates.has_more is False
    assert batch_dates.next_cursor is None

    with pytest.raises(ValueError):
        await get_suspicious_reviews_batch(ctx=ctx, after_id="cursor-invalido")


async def test_get_unrated_reviews_batch_joins_movie_titles_in_single_in_query() -> None:
    ctx = _make_ctx()
    movie_oid_1 = ObjectId("573a1390f29313caabcd4135")
    movie_oid_2 = ObjectId("573a1390f29313caabcd4136")
    rev_oid_1 = ObjectId("65a1b2c3d4e5f60718293f11")
    rev_oid_2 = ObjectId("65a1b2c3d4e5f60718293f12")

    ctx.db.reviews.find = MagicMock(
        return_value=_FakeCursor(
            [
                {"_id": rev_oid_1, "movie_id": movie_oid_1, "comment": "Obra maestra"},
                {"_id": rev_oid_2, "movie_id": movie_oid_2, "comment": "Floja"},
            ]
        )
    )
    ctx.db.movies.find = MagicMock(
        return_value=_FakeCursor([{"_id": movie_oid_1, "title": "Matrix"}])
    )

    batch = await get_unrated_reviews_batch(ctx=ctx, limit=25)

    ctx.db.reviews.find.assert_called_once_with(
        {"rating": None},
        {"_id": 1, "movie_id": 1, "comment": 1},
    )
    ctx.db.movies.find.assert_called_once_with(
        {"_id": {"$in": [movie_oid_1, movie_oid_2]}},
        {"_id": 1, "title": 1},
    )
    assert [item.movie_title for item in batch.items] == ["Matrix", None]
    assert batch.has_more is False
    assert batch.next_cursor is None
