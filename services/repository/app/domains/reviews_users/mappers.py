from datetime import datetime, timezone
import math
from typing import Any

import strawberry

from app.domains.reviews_users.types import Review, User
from app.scalars import to_iso_utc

REVIEW_FIELD_MAP: dict[str, list[str]] = {
    "id": ["_id"],
    "movieId": ["movie_id"],
    "userId": ["user_id"],
    "userName": ["user_name"],
    "userEmail": ["user_email"],
    "rating": ["rating"],
    "comment": ["comment"],
    "date": ["date"],
    "source": ["source"],
}

_VALID_STR_RATINGS = frozenset({"1", "2", "3", "4", "5"})


def _parse_rating(raw: Any) -> int | None:
    """Normaliza ratings válidos 1..5 desde int o string y descarta booleanos y fuera de rango."""
    if isinstance(raw, int) and not isinstance(raw, bool):
        return raw if 1 <= raw <= 5 else None
    if isinstance(raw, str):
        stripped = raw.strip()
        if stripped in _VALID_STR_RATINGS:
            return int(stripped)
    return None


def _parse_date(raw: Any) -> str | None:
    """Convierte fechas heterogéneas (datetime, epoch ms o string conocido) a ISO-8601 UTC."""
    if isinstance(raw, datetime):
        return to_iso_utc(raw)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        if math.isnan(raw) or math.isinf(raw):
            return None
        try:
            dt = datetime.fromtimestamp(raw / 1000.0, tz=timezone.utc)
            return to_iso_utc(dt)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        normalized = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            return to_iso_utc(datetime.fromisoformat(normalized))
        except ValueError:
            pass
        for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return to_iso_utc(datetime.strptime(text, fmt))
            except ValueError:
                continue
    return None


def map_review(doc: dict[str, Any]) -> Review:
    """Mapea un documento crudo o curado de MongoDB `reviews` al tipo GraphQL `Review`."""
    raw_id = doc.get("_id")
    raw_movie_id = doc.get("movie_id")
    raw_user_id = doc.get("user_id")
    raw_user_name = doc.get("user_name")
    raw_user_email = doc.get("user_email")
    raw_comment = doc.get("comment")
    raw_source = doc.get("source")

    return Review(
        id=strawberry.ID("" if raw_id is None else str(raw_id)),
        movie_id=strawberry.ID("" if raw_movie_id is None else str(raw_movie_id)),
        user_id=(
            raw_user_id
            if isinstance(raw_user_id, str)
            else ("" if raw_user_id is None else str(raw_user_id))
        ),
        user_name=raw_user_name if isinstance(raw_user_name, str) else None,
        user_email=raw_user_email if isinstance(raw_user_email, str) else None,
        rating=_parse_rating(doc.get("rating")),
        comment=raw_comment if isinstance(raw_comment, str) else "",
        date=_parse_date(doc.get("date")),
        source=raw_source if isinstance(raw_source, str) and raw_source else "dataset",
    )


def map_user(doc: dict[str, Any]) -> User:
    """Mapea un documento de `users` al tipo GraphQL `User`."""
    uid = "" if doc.get("_id") is None else str(doc["_id"])
    raw_name = doc.get("displayName")
    display_name = raw_name if isinstance(raw_name, str) and raw_name else uid
    raw_email = doc.get("email")
    email = raw_email if isinstance(raw_email, str) else None
    return User(
        id=strawberry.ID(uid),
        display_name=display_name,
        email=email,
    )
