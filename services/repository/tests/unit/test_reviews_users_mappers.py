from datetime import datetime, timezone

from bson import ObjectId
import pytest

from app.domains.reviews_users.mappers import REVIEW_FIELD_MAP, map_review, map_user


def _base_review_doc(**overrides: object) -> dict[str, object]:
    doc: dict[str, object] = {
        "_id": ObjectId("65a1b2c3d4e5f60718293a4b"),
        "movie_id": ObjectId("573a1390f29313caabcd4135"),
        "user_id": "usr_0042",
        "user_name": "Ada Lovelace",
        "user_email": "ada@example.com",
        "rating": 5,
        "comment": "Excelente película.",
        "date": datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
    }
    doc.update(overrides)
    return doc


@pytest.mark.parametrize(
    ("raw_rating", "expected"),
    [
        (1, 1),
        (5, 5),
        ("4", 4),
        ("1", 1),
        ("5", 5),
        (0, None),
        (6, None),
        (10, None),
        (999, None),
        (-1, None),
        ("0", None),
        ("999", None),
        (None, None),
        (True, None),
        (False, None),
    ],
)
def test_map_review_normalizes_rating(raw_rating: object, expected: int | None) -> None:
    review = map_review(_base_review_doc(rating=raw_rating))
    assert review.rating == expected


@pytest.mark.parametrize(
    ("raw_date", "expected"),
    [
        (datetime(2024, 5, 1, 12, 30, 0, tzinfo=timezone.utc), "2024-05-01T12:30:00Z"),
        (datetime(2024, 5, 1, 12, 30, 0), "2024-05-01T12:30:00Z"),
        (1707057516000, "2024-02-04T14:38:36Z"),
        ("06/04/2024", "2024-04-06T00:00:00Z"),
        ("2026-02-18", "2026-02-18T00:00:00Z"),
        ("2024-05-01T10:20:30Z", "2024-05-01T10:20:30Z"),
        ("yesterday", None),
        ("circa 2023", None),
        ("", None),
        (None, None),
        (True, None),
    ],
)
def test_map_review_normalizes_date(raw_date: object, expected: str | None) -> None:
    review = map_review(_base_review_doc(date=raw_date))
    assert review.date == expected


def test_map_review_defaults_source_and_comment() -> None:
    review_dataset = map_review(_base_review_doc(comment=None))
    assert review_dataset.comment == ""
    assert review_dataset.source == "dataset"
    assert str(review_dataset.id) == "65a1b2c3d4e5f60718293a4b"
    assert str(review_dataset.movie_id) == "573a1390f29313caabcd4135"

    review_user = map_review(_base_review_doc(source="user"))
    assert review_user.source == "user"


def test_map_user_fallback_display_name() -> None:
    user = map_user({"_id": "usr_0001", "displayName": None, "email": "u1@example.com"})
    assert str(user.id) == "usr_0001"
    assert user.display_name == "usr_0001"
    assert user.email == "u1@example.com"


def test_review_field_map_covers_all_graphql_fields() -> None:
    expected_keys = {
        "id",
        "movieId",
        "userId",
        "userName",
        "userEmail",
        "rating",
        "comment",
        "date",
        "source",
    }
    assert set(REVIEW_FIELD_MAP.keys()) == expected_keys
