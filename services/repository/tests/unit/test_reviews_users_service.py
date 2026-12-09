from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError
import pytest

from app.domains.reviews_users import service

MOVIE_ID = "507f1f77bcf86cd799439011"


def _mock_db() -> MagicMock:
    db = MagicMock()
    db.reviews = MagicMock()
    return db


async def test_get_review_by_user_and_movie_returns_mapped_review() -> None:
    db = _mock_db()
    review_oid = ObjectId()
    db.reviews.find_one = AsyncMock(
        return_value={
            "_id": review_oid,
            "movie_id": ObjectId(MOVIE_ID),
            "user_id": "usr_0001",
            "user_name": "Ana",
            "user_email": "ana@example.com",
            "rating": 4,
            "comment": "Muy buena",
            "date": datetime(2026, 12, 3, 12, 34, 56, tzinfo=timezone.utc),
            "source": "user",
        }
    )

    review = await service.get_review_by_user_and_movie(db, "usr_0001", MOVIE_ID)

    assert review is not None
    assert review.id == str(review_oid)
    assert review.movie_id == MOVIE_ID
    assert review.user_id == "usr_0001"
    assert review.rating == 4
    assert review.comment == "Muy buena"
    assert review.source == "user"
    db.reviews.find_one.assert_awaited_once_with(
        {"user_id": "usr_0001", "movie_id": ObjectId(MOVIE_ID)},
        sort=[("date", -1), ("_id", -1)],
    )


async def test_get_review_by_user_and_movie_returns_none_when_missing() -> None:
    db = _mock_db()
    db.reviews.find_one = AsyncMock(return_value=None)

    assert await service.get_review_by_user_and_movie(db, "usr_2000", MOVIE_ID) is None


@pytest.mark.parametrize(
    ("user_id", "movie_id"),
    [
        ("usr_2001", MOVIE_ID),
        ("usuario", MOVIE_ID),
        ("usr_0001", "no-es-object-id"),
    ],
)
async def test_get_review_by_user_and_movie_rejects_invalid_ids(
    user_id: str,
    movie_id: str,
) -> None:
    db = _mock_db()
    db.reviews.find_one = AsyncMock()

    with pytest.raises(Exception) as exc_info:
        await service.get_review_by_user_and_movie(db, user_id, movie_id)

    assert exc_info.value.extensions["code"] == "BAD_USER_INPUT"
    db.reviews.find_one.assert_not_awaited()


async def test_get_review_by_user_and_movie_maps_mongo_errors() -> None:
    db = _mock_db()
    db.reviews.find_one = AsyncMock(side_effect=ServerSelectionTimeoutError("sin conexión"))

    with pytest.raises(Exception) as exc_info:
        await service.get_review_by_user_and_movie(db, "usr_0001", MOVIE_ID)

    assert exc_info.value.extensions["code"] == "DATABASE_UNAVAILABLE"


def _bulk_db(existing_movie_ids: list[ObjectId]) -> MagicMock:
    db = _mock_db()
    db.movies = MagicMock()
    cursor = MagicMock()
    cursor.to_list = AsyncMock(return_value=[{"_id": oid} for oid in existing_movie_ids])
    db.movies.find = MagicMock(return_value=cursor)
    db.reviews.bulk_write = AsyncMock(
        return_value=MagicMock(matched_count=1, modified_count=1, upserted_count=0, deleted_count=0)
    )
    return db


def _settings() -> MagicMock:
    settings = MagicMock()
    settings.max_bulk_size = 5000
    return settings


async def test_bulk_curate_reviews_reassigns_movie_id_to_existing_movie() -> None:
    from app.domains.reviews_users.types import ReviewCurationPatchInput

    review_oid = ObjectId()
    db = _bulk_db([ObjectId(MOVIE_ID)])
    patch = ReviewCurationPatchInput(id=str(review_oid), movie_id=MOVIE_ID)

    result = await service.bulk_curate_reviews(db, _settings(), [patch], None)

    assert result.modified_count == 1
    (ops,), _ = db.reviews.bulk_write.call_args
    assert ops[0]._doc == {"$set": {"movie_id": ObjectId(MOVIE_ID)}}


async def test_bulk_curate_reviews_rejects_reassignment_to_missing_movie() -> None:
    from app.domains.reviews_users.types import ReviewCurationPatchInput

    db = _bulk_db([])
    patch = ReviewCurationPatchInput(id=str(ObjectId()), movie_id=MOVIE_ID)

    with pytest.raises(Exception) as exc_info:
        await service.bulk_curate_reviews(db, _settings(), [patch], None)

    assert exc_info.value.extensions["code"] == "NOT_FOUND"
    db.reviews.bulk_write.assert_not_awaited()


async def test_bulk_curate_reviews_rejects_null_movie_id() -> None:
    from app.domains.reviews_users.types import ReviewCurationPatchInput

    db = _bulk_db([])
    patch = ReviewCurationPatchInput(id=str(ObjectId()), movie_id=None)

    with pytest.raises(Exception) as exc_info:
        await service.bulk_curate_reviews(db, _settings(), [patch], None)

    assert exc_info.value.extensions["code"] == "BAD_USER_INPUT"


def _aggregate_db(docs: list[dict]) -> MagicMock:
    db = _mock_db()
    cursor = MagicMock()
    cursor.to_list = AsyncMock(return_value=docs)
    db.reviews.aggregate = AsyncMock(return_value=cursor)
    return db


def _page_settings() -> MagicMock:
    settings = MagicMock()
    settings.max_page_limit = 100
    return settings


async def test_get_reviews_by_user_maps_title_and_builds_pipeline() -> None:
    review_oid = ObjectId()
    db = _aggregate_db(
        [
            {
                "_id": review_oid,
                "movie_id": ObjectId(MOVIE_ID),
                "user_id": "usr_0001",
                "rating": "5",
                "comment": "Excelente",
                "date": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "_movie": [{"_id": ObjectId(MOVIE_ID), "title": "Matrix"}],
            }
        ]
    )

    items = await service.get_reviews_by_user(db, _page_settings(), "usr_0001", 4, 3)

    assert len(items) == 1
    assert items[0].id == str(review_oid)
    assert items[0].movie_id == MOVIE_ID
    assert items[0].movie_title == "Matrix"
    assert items[0].rating == 5
    (pipeline,), _ = db.reviews.aggregate.call_args
    assert pipeline[0]["$match"] == {
        "user_id": "usr_0001",
        "rating": {"$in": [4, 5, "4", "5"]},
    }
    assert pipeline[2]["$sort"] == {"_rating_num": -1, "date": -1, "_id": -1}
    assert pipeline[-1] == {"$limit": 3}


@pytest.mark.parametrize(
    ("user_id", "min_rating", "limit"),
    [("usr_9999", 4, 3), ("usr_0001", 0, 3), ("usr_0001", 6, 3), ("usr_0001", 4, 0), ("usr_0001", 4, 101)],
)
async def test_get_reviews_by_user_rejects_invalid_input(
    user_id: str, min_rating: int, limit: int
) -> None:
    db = _aggregate_db([])

    with pytest.raises(Exception) as exc_info:
        await service.get_reviews_by_user(db, _page_settings(), user_id, min_rating, limit)

    assert exc_info.value.extensions["code"] == "BAD_USER_INPUT"
    db.reviews.aggregate.assert_not_awaited()
