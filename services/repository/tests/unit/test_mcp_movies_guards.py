from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
import pytest

from app.config import Settings
from app.domains.movies.types import QuarantineResult
from app.domains.ops.types import (
    AuditAnomalyType,
    AuditCollection,
    AuditEntryStatus,
)
from app.mcp.context import MCPContext
from app.mcp.contract_checks import movie_any_violation_filter
from app.mcp.schemas import MovieFixItem, MovieQuarantineItem
from app.mcp.tools import movies_curation
from app.pagination import BulkWriteResult


def _make_cursor(docs: list[dict]) -> MagicMock:
    cursor = MagicMock()
    cursor.sort.return_value = cursor
    cursor.limit.return_value = cursor
    cursor.to_list = AsyncMock(return_value=docs)
    return cursor


def _make_ctx(
    docs_sequence: list[list[dict]] | None = None,
    *,
    max_batch_size: int = 100,
) -> MCPContext:
    db = MagicMock()
    db.movies = MagicMock()
    db.movies_quarantine = MagicMock()
    db.audit_logs = MagicMock()
    if docs_sequence is not None:
        cursors = [_make_cursor(docs) for docs in docs_sequence]
        db.movies.find.side_effect = cursors
    else:
        db.movies.find.return_value = _make_cursor([])
    settings = Settings(mcp_max_batch_size=max_batch_size)
    return MCPContext(db=db, settings=settings)


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("year", 1800),
        ("year", True),
        ("runtime", -5),
        ("genres", []),
        ("imdb_rating", 15),
        ("title", "  Bad  "),
    ],
)
async def test_apply_movie_curation_rejects_invalid_fix_values(
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    bad_value: object,
) -> None:
    oid = ObjectId()
    doc = {
        "_id": oid,
        "title": "Sample Movie",
        "year": "1999",
        "runtime": -1,
        "genres": [],
        "imdb": {"rating": 99, "votes": 100},
    }
    ctx = _make_ctx([[doc]])
    mock_bulk_curate = AsyncMock()
    mock_quarantine = AsyncMock()
    mock_insert_audit = AsyncMock()
    monkeypatch.setattr(movies_curation, "bulk_curate_movies", mock_bulk_curate)
    monkeypatch.setattr(movies_curation, "quarantine_movies", mock_quarantine)
    monkeypatch.setattr(movies_curation, "insert_audit_logs", mock_insert_audit)

    result = await movies_curation.apply_movie_curation_decisions(
        ctx,
        run_id="run-001",
        model="gemini-test",
        fixes=[
            MovieFixItem(
                movie_id=str(oid),
                field=field,  # type: ignore[arg-type]
                new_value=bad_value,
                reason="Corrección inválida",
            )
        ],
    )

    assert result.applied_fixes == 0
    assert result.quarantined_movies == 0
    assert result.audit_logs_written == 0
    assert len(result.rejected) == 1
    assert result.rejected[0].item_id == str(oid)
    mock_bulk_curate.assert_not_awaited()
    mock_quarantine.assert_not_awaited()
    mock_insert_audit.assert_not_awaited()


async def test_apply_movie_curation_rejects_duplicate_equal_to_canonical(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    same_id = str(ObjectId())
    ctx = _make_ctx()
    mock_quarantine = AsyncMock()
    mock_insert_audit = AsyncMock()
    monkeypatch.setattr(movies_curation, "quarantine_movies", mock_quarantine)
    monkeypatch.setattr(movies_curation, "insert_audit_logs", mock_insert_audit)

    result = await movies_curation.apply_movie_curation_decisions(
        ctx,
        run_id="run-002",
        model="gemini-test",
        quarantine=[
            MovieQuarantineItem(
                duplicate_movie_id=same_id,
                canonical_movie_id=same_id,
                reason="Duplicado idéntico",
            )
        ],
    )

    assert result.quarantined_movies == 0
    assert result.audit_logs_written == 0
    assert len(result.rejected) == 1
    assert result.rejected[0].item_id == same_id
    ctx.db.movies.find.assert_not_called()
    mock_quarantine.assert_not_awaited()
    mock_insert_audit.assert_not_awaited()


async def test_apply_movie_curation_rejects_missing_canonical_movie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dup_oid = ObjectId()
    missing_can_oid = ObjectId()
    dup_doc = {"_id": dup_oid, "title": "Duplicated", "year": 2001}
    ctx = _make_ctx([[dup_doc]])
    mock_quarantine = AsyncMock()
    mock_insert_audit = AsyncMock()
    monkeypatch.setattr(movies_curation, "quarantine_movies", mock_quarantine)
    monkeypatch.setattr(movies_curation, "insert_audit_logs", mock_insert_audit)

    result = await movies_curation.apply_movie_curation_decisions(
        ctx,
        run_id="run-003",
        model="gemini-test",
        quarantine=[
            MovieQuarantineItem(
                duplicate_movie_id=str(dup_oid),
                canonical_movie_id=str(missing_can_oid),
                reason="Duplicado sin canónica",
            )
        ],
    )

    assert result.quarantined_movies == 0
    assert result.audit_logs_written == 0
    assert len(result.rejected) == 1
    assert result.rejected[0].item_id == str(dup_oid)
    mock_quarantine.assert_not_awaited()
    mock_insert_audit.assert_not_awaited()


async def test_apply_movie_curation_captures_real_before_and_writes_audit_logs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fix_oid = ObjectId()
    dup_oid = ObjectId()
    can_oid = ObjectId()

    fix_doc = {
        "_id": fix_oid,
        "title": "  The Matrix  ",
        "year": "1999",
        "runtime": 136,
        "genres": ["Action"],
        "imdb": {"rating": "8.7", "votes": 1500000},
    }
    dup_doc = {
        "_id": dup_oid,
        "title": "The Matrix",
        "year": 1999,
        "runtime": 136,
    }
    can_doc = {
        "_id": can_oid,
        "title": "The Matrix",
        "year": 1999,
        "runtime": 136,
        "plot": "A computer hacker learns...",
    }

    ctx = _make_ctx([[fix_doc], [dup_doc, can_doc]])
    mock_bulk_curate = AsyncMock(
        return_value=BulkWriteResult(
            matched_count=1,
            modified_count=1,
            upserted_count=0,
            deleted_count=0,
        )
    )
    mock_quarantine = AsyncMock(
        return_value=QuarantineResult(
            quarantined_count=1,
            deleted_count=1,
            missing_ids=[],
        )
    )
    mock_insert_audit = AsyncMock(
        return_value=BulkWriteResult(
            matched_count=0,
            modified_count=0,
            upserted_count=4,
            deleted_count=0,
        )
    )
    monkeypatch.setattr(movies_curation, "bulk_curate_movies", mock_bulk_curate)
    monkeypatch.setattr(movies_curation, "quarantine_movies", mock_quarantine)
    monkeypatch.setattr(movies_curation, "insert_audit_logs", mock_insert_audit)

    result = await movies_curation.apply_movie_curation_decisions(
        ctx,
        run_id="run-004",
        model="gemini-2.5-flash",
        fixes=[
            MovieFixItem(
                movie_id=str(fix_oid),
                field="year",
                new_value=1999,
                reason="Convertir año string a entero",
                justification="El año venía como cadena '1999'",
            ),
            MovieFixItem(
                movie_id=str(fix_oid),
                field="imdb_rating",
                new_value=8.7,
                reason="Convertir rating string a float",
            ),
            MovieFixItem(
                movie_id=str(fix_oid),
                field="title",
                new_value="The Matrix",
                reason="Recortar espacios en título",
            ),
        ],
        quarantine=[
            MovieQuarantineItem(
                duplicate_movie_id=str(dup_oid),
                canonical_movie_id=str(can_oid),
                reason="Misma película con menor metadata",
            )
        ],
    )

    assert result.applied_fixes == 3
    assert result.quarantined_movies == 1
    assert result.audit_logs_written == 4
    assert result.rejected == []

    mock_bulk_curate.assert_awaited_once()
    patches = mock_bulk_curate.await_args.args[2]
    assert len(patches) == 1
    assert str(patches[0].id) == str(fix_oid)
    assert patches[0].year == 1999
    assert patches[0].title == "The Matrix"
    assert patches[0].imdb.rating == 8.7

    mock_quarantine.assert_awaited_once()
    q_inputs = mock_quarantine.await_args.args[2]
    assert len(q_inputs) == 1
    assert str(q_inputs[0].id) == str(dup_oid)
    assert str(q_inputs[0].canonical_movie_id) == str(can_oid)
    assert q_inputs[0].run_id == "run-004"

    mock_insert_audit.assert_awaited_once()
    audit_entries = mock_insert_audit.await_args.args[2]
    assert len(audit_entries) == 4

    year_entry, rating_entry, title_entry, dup_entry = audit_entries
    assert year_entry.anomaly_type == AuditAnomalyType.invalid_year
    assert year_entry.collection == AuditCollection.movies
    assert year_entry.field == "year"
    assert year_entry.before == "1999"
    assert year_entry.after == 1999
    assert year_entry.status == AuditEntryStatus.fixed
    assert year_entry.llm is not None
    assert year_entry.llm.model == "gemini-2.5-flash"
    assert year_entry.llm.justification == "El año venía como cadena '1999'"

    assert rating_entry.anomaly_type == AuditAnomalyType.invalid_imdb_rating
    assert rating_entry.field == "imdb.rating"
    assert rating_entry.before == "8.7"
    assert rating_entry.after == 8.7

    assert title_entry.anomaly_type == AuditAnomalyType.title_whitespace
    assert title_entry.field == "title"
    assert title_entry.before == "  The Matrix  "
    assert title_entry.after == "The Matrix"

    assert dup_entry.anomaly_type == AuditAnomalyType.duplicate_movie
    assert dup_entry.field == "_id"
    assert dup_entry.document_id == str(dup_oid)
    assert dup_entry.before == {
        "_id": {"$oid": str(dup_oid)},
        "title": "The Matrix",
        "year": 1999,
        "runtime": 136,
    }
    assert dup_entry.after == {"canonicalMovieId": str(can_oid)}
    assert dup_entry.status == AuditEntryStatus.quarantined


async def test_apply_movie_curation_enforces_batch_limit() -> None:
    ctx = _make_ctx(max_batch_size=1)
    oid1 = str(ObjectId())
    oid2 = str(ObjectId())

    with pytest.raises(ValueError, match="excede el máximo permitido"):
        await movies_curation.apply_movie_curation_decisions(
            ctx,
            run_id="run-005",
            fixes=[
                MovieFixItem(movie_id=oid1, field="year", new_value=2000, reason="r1"),
                MovieFixItem(movie_id=oid2, field="year", new_value=2001, reason="r2"),
            ],
        )


async def test_get_anomalous_movies_batch_field_violations_cursor_and_validation() -> None:
    oid1 = ObjectId("507f1f77bcf86cd799439011")
    oid2 = ObjectId("507f1f77bcf86cd799439012")
    oid3 = ObjectId("507f1f77bcf86cd799439013")
    after_oid = ObjectId("507f1f77bcf86cd799439010")

    docs = [
        {"_id": oid1, "title": "  Alpha  ", "year": 2000, "runtime": 90, "genres": ["Drama"], "imdb": {"rating": 7.1, "votes": 10}},
        {"_id": oid2, "title": "Beta", "year": 1800, "runtime": 90, "genres": ["Drama"], "imdb": {"rating": 7.1, "votes": 10}},
        {"_id": oid3, "title": "Gamma", "year": 2002, "runtime": -1, "genres": ["Drama"], "imdb": {"rating": 7.1, "votes": 10}},
    ]
    ctx = _make_ctx([docs])

    out = await movies_curation.get_anomalous_movies_batch(
        ctx,
        focus="field_violations",
        limit=2,
        after_id=str(after_oid),
    )

    assert out.focus == "field_violations"
    assert out.has_more is True
    assert out.next_cursor == str(oid2)
    assert len(out.items) == 2
    assert out.items[0].violations == ["title_whitespace"]
    assert out.items[1].violations == ["invalid_year"]

    find_call = ctx.db.movies.find.call_args
    assert find_call.args[0] == {
        "$and": [movie_any_violation_filter(), {"_id": {"$gt": after_oid}}]
    }

    with pytest.raises(ValueError):
        await movies_curation.get_anomalous_movies_batch(
            ctx,
            focus="field_violations",
            after_id="not-an-object-id",
        )


async def test_get_anomalous_movies_batch_duplicate_groups_pagination() -> None:
    docs = [
        {"_id": ObjectId("507f1f77bcf86cd799439011"), "title": "  Alpha  ", "year": 2000, "runtime": 100, "directors": ["Dir A"], "imdb": {"votes": 50}, "plot": "short"},
        {"_id": ObjectId("507f1f77bcf86cd799439012"), "title": "alpha", "year": 2000, "runtime": 100, "directors": ["Dir A"], "imdb": {"votes": 120}, "plot": "much longer plot"},
        {"_id": ObjectId("507f1f77bcf86cd799439013"), "title": "Beta", "year": 2005, "runtime": 95, "directors": [], "imdb": {"votes": 10}, "plot": "x"},
        {"_id": ObjectId("507f1f77bcf86cd799439014"), "title": "Beta", "year": 2005, "runtime": 95, "directors": [], "imdb": {"votes": 15}, "plot": "xy"},
        {"_id": ObjectId("507f1f77bcf86cd799439015"), "title": "Unique", "year": 2010, "runtime": 80, "directors": [], "imdb": {"votes": 5}, "plot": "abc"},
        {"_id": ObjectId("507f1f77bcf86cd799439016"), "title": "   ", "year": 2010},
        {"_id": ObjectId("507f1f77bcf86cd799439017"), "title": "", "year": 2010},
    ]
    ctx = _make_ctx([docs, docs])

    page1 = await movies_curation.get_anomalous_movies_batch(
        ctx,
        focus="duplicate_groups",
        limit=1,
    )
    assert page1.focus == "duplicate_groups"
    assert page1.has_more is True
    assert page1.next_cursor == "alpha::2000"
    assert len(page1.duplicate_groups) == 1
    assert page1.duplicate_groups[0].candidates[1].plot_length == len("much longer plot")

    page2 = await movies_curation.get_anomalous_movies_batch(
        ctx,
        focus="duplicate_groups",
        limit=1,
        after_id=page1.next_cursor,
    )
    assert page2.has_more is False
    assert page2.next_cursor is None
    assert len(page2.duplicate_groups) == 1
    assert page2.duplicate_groups[0].key == "beta::2005"


def test_movie_year_max_is_current_year(monkeypatch) -> None:
    from app.mcp import contract_checks

    monkeypatch.setattr(contract_checks, "current_utc_year", lambda: 2026)
    assert contract_checks.is_valid_movie_year(2026) is True
    assert contract_checks.is_valid_movie_year(2027) is False
    assert contract_checks.is_valid_movie_year(1888) is True
    assert {"year": {"$gt": 2026}} in contract_checks.movie_invalid_year_filter()["$or"]
