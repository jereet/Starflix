from datetime import datetime
import math
import re
from typing import Any

import strawberry

from app.domains.movies.types import Movie, MovieAwards, MovieImdb
from app.scalars import MOVIE_YEAR_MIN, current_utc_year, to_iso_utc

_PURE_INT_RE = re.compile(r"^[+-]?\d+$")
_PURE_FLOAT_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)$")
_THOUSANDS_INT_RE = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)$")
_GENRE_SPLIT_RE = re.compile(r"[,/|]")

RUNTIME_MIN = 1
RUNTIME_MAX = 600
IMDB_RATING_MIN = 0.0
IMDB_RATING_MAX = 10.0

MOVIE_FIELD_MAP: dict[str, list[str]] = {
    "id": ["_id"],
    "title": ["title"],
    "year": ["year"],
    "runtime": ["runtime"],
    "genres": ["genres"],
    "directors": ["directors"],
    "cast": ["cast"],
    "writers": ["writers"],
    "languages": ["languages"],
    "countries": ["countries"],
    "plot": ["plot"],
    "fullplot": ["fullplot"],
    "poster": ["poster"],
    "imdb": ["imdb"],
    "awards": ["awards"],
    "metacritic": ["metacritic"],
    "rated": ["rated"],
    "released": ["released"],
    "type": ["type"],
}


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _parse_int_in_range(value: Any, min_val: int, max_val: int) -> int | None:
    if _is_int(value):
        return value if min_val <= value <= max_val else None
    if isinstance(value, str):
        cleaned = value.strip()
        if not _PURE_INT_RE.match(cleaned):
            return None
        parsed = int(cleaned)
        return parsed if min_val <= parsed <= max_val else None
    return None


def _parse_int_optional(value: Any) -> int | None:
    if _is_int(value):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if not _PURE_INT_RE.match(cleaned):
            return None
        return int(cleaned)
    return None


def _parse_optional_str(value: Any) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else None
    return None


def _parse_str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        if isinstance(value, str):
            cleaned = value.strip()
            return [cleaned] if cleaned else []
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned:
                result.append(cleaned)
    return result


def parse_genres_value(value: Any) -> list[str]:
    """Normaliza géneros desde lista o string delimitado preservando orden sin duplicados."""
    tokens: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                cleaned = item.strip()
                if cleaned:
                    tokens.append(cleaned)
    elif isinstance(value, str):
        for part in _GENRE_SPLIT_RE.split(value):
            cleaned = part.strip()
            if cleaned:
                tokens.append(cleaned)

    seen: set[str] = set()
    unique: list[str] = []
    for token in tokens:
        if token not in seen:
            seen.add(token)
            unique.append(token)
    return unique


def _parse_imdb_rating(value: Any) -> float | None:
    parsed: float | None = None
    if _is_number(value):
        parsed = float(value)
    elif isinstance(value, str):
        cleaned = value.strip()
        if cleaned and _PURE_FLOAT_RE.match(cleaned):
            candidate = float(cleaned)
            if math.isfinite(candidate):
                parsed = candidate

    if parsed is None:
        return None
    if IMDB_RATING_MIN <= parsed <= IMDB_RATING_MAX:
        return parsed
    return None


def _parse_imdb_votes(value: Any) -> int | None:
    if _is_int(value):
        return value if value >= 0 else None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned or not _THOUSANDS_INT_RE.match(cleaned):
            return None
        parsed = int(cleaned.replace(",", ""))
        return parsed if parsed >= 0 else None
    return None


def _map_imdb(raw_imdb: Any) -> MovieImdb | None:
    if not isinstance(raw_imdb, dict):
        return None
    return MovieImdb(
        rating=_parse_imdb_rating(raw_imdb.get("rating")),
        votes=_parse_imdb_votes(raw_imdb.get("votes")),
        id=_parse_int_optional(raw_imdb.get("id")),
    )


def _map_awards(raw_awards: Any) -> MovieAwards | None:
    if not isinstance(raw_awards, dict):
        return None
    return MovieAwards(
        wins=_parse_int_optional(raw_awards.get("wins")),
        nominations=_parse_int_optional(raw_awards.get("nominations")),
        text=_parse_optional_str(raw_awards.get("text")),
    )


def _parse_released(value: Any) -> str | None:
    if isinstance(value, datetime):
        return to_iso_utc(value)
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else None
    return None


def map_movie(doc: dict[str, Any]) -> Movie:
    """Mapea un documento crudo o curado de `movies` a `Movie` sin mutar `doc`."""
    raw_title = doc.get("title")
    title = "" if raw_title is None else str(raw_title)

    return Movie(
        id=strawberry.ID(str(doc["_id"])),
        title=title,
        year=_parse_int_in_range(doc.get("year"), MOVIE_YEAR_MIN, current_utc_year()),
        runtime=_parse_int_in_range(doc.get("runtime"), RUNTIME_MIN, RUNTIME_MAX),
        genres=parse_genres_value(doc.get("genres")),
        directors=_parse_str_list(doc.get("directors")),
        cast=_parse_str_list(doc.get("cast")),
        writers=_parse_str_list(doc.get("writers")),
        languages=_parse_str_list(doc.get("languages")),
        countries=_parse_str_list(doc.get("countries")),
        plot=_parse_optional_str(doc.get("plot")),
        fullplot=_parse_optional_str(doc.get("fullplot")),
        poster=_parse_optional_str(doc.get("poster")),
        imdb=_map_imdb(doc.get("imdb")),
        awards=_map_awards(doc.get("awards")),
        metacritic=_parse_int_optional(doc.get("metacritic")),
        rated=_parse_optional_str(doc.get("rated")),
        released=_parse_released(doc.get("released")),
        type=_parse_optional_str(doc.get("type")),
    )
