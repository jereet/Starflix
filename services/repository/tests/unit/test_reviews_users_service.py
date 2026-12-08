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
