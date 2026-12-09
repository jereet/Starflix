"""Filtros MongoDB y validadores de dominio 100 % agnósticos del dataset semilla.

Toda detección de anomalías se deriva exclusivamente de:
1. Tipo BSON y formato canónico esperado.
2. Rango de dominio válido.
3. Señales estructurales/estadísticas agnósticas en texto libre.
4. Integridad relacional y unicidad entre documentos.
"""

import re
from typing import Any

from app.scalars import MOVIE_YEAR_MIN, VALID_USER_ID_PATTERN, current_utc_year

MOVIE_RUNTIME_MIN = 1
MOVIE_RUNTIME_MAX = 600
IMDB_RATING_MIN = 0.0
IMDB_RATING_MAX = 10.0
REVIEW_RATING_MIN = 1
REVIEW_RATING_MAX = 5
SHORT_COMMENT_MAX_LEN = 10
REPEATED_COMMENT_MIN_COUNT = 3

_WHITESPACE_ANOMALY_RE = re.compile(r"(^\s|\s$|\s{2,})")

# --- Filtros MongoDB de contrato para movies ---

MOVIE_TITLE_WHITESPACE_FILTER: dict[str, Any] = {
    "title": {"$type": "string", "$regex": r"(^\s|\s$|\s{2,})"}
}


def movie_invalid_year_filter() -> dict[str, Any]:
    """Filtro de `year` inválido; el máximo es el año en curso al momento de la consulta."""
    return {
        "$or": [
            {"year": {"$not": {"$type": ["int", "long"]}}},
            {"year": {"$lt": MOVIE_YEAR_MIN}},
            {"year": {"$gt": current_utc_year()}},
        ]
    }


MOVIE_INVALID_RUNTIME_FILTER: dict[str, Any] = {
    "$or": [
        {"runtime": {"$exists": False}},
        {"runtime": {"$not": {"$type": ["int", "long"]}}},
        {"runtime": {"$lt": MOVIE_RUNTIME_MIN}},
        {"runtime": {"$gt": MOVIE_RUNTIME_MAX}},
    ]
}

MOVIE_INVALID_GENRES_FILTER: dict[str, Any] = {
    "$or": [
        {"genres": {"$exists": False}},
        {"genres": {"$not": {"$type": "array"}}},
        {"genres": {"$size": 0}},
        {"genres": {"$elemMatch": {"$not": {"$type": "string"}}}},
        {"genres": {"$elemMatch": {"$type": "string", "$regex": r"(^\s|\s$|^$)"}}},
    ]
}

MOVIE_INVALID_IMDB_RATING_FILTER: dict[str, Any] = {
    "$or": [
        {"imdb.rating": {"$not": {"$type": ["double", "int", "long", "decimal"]}}},
        {"imdb.rating": {"$lt": IMDB_RATING_MIN}},
        {"imdb.rating": {"$gt": IMDB_RATING_MAX}},
    ]
}

MOVIE_INVALID_IMDB_VOTES_FILTER: dict[str, Any] = {
    "$or": [
        {"imdb.votes": {"$not": {"$type": ["int", "long"]}}},
        {"imdb.votes": {"$lt": 0}},
    ]
}

MOVIE_INVALID_IMDB_FILTER: dict[str, Any] = {
    "$or": [
        MOVIE_INVALID_IMDB_RATING_FILTER,
        MOVIE_INVALID_IMDB_VOTES_FILTER,
    ]
}


def movie_any_violation_filter() -> dict[str, Any]:
    return {
        "$or": [
            MOVIE_TITLE_WHITESPACE_FILTER,
            movie_invalid_year_filter(),
            MOVIE_INVALID_RUNTIME_FILTER,
            MOVIE_INVALID_GENRES_FILTER,
            MOVIE_INVALID_IMDB_RATING_FILTER,
            MOVIE_INVALID_IMDB_VOTES_FILTER,
        ]
    }


# --- Filtros MongoDB de contrato para reviews ---

REVIEW_SEED_FILTER: dict[str, Any] = {"source": {"$ne": "user"}}

REVIEW_UNRATED_FILTER: dict[str, Any] = {"rating": None}

REVIEW_OUT_OF_RANGE_OR_NON_INT_RATING_FILTER: dict[str, Any] = {
    "rating": {"$ne": None},
    "$or": [
        {"rating": {"$not": {"$type": ["int", "long"]}}},
        {"rating": {"$lt": REVIEW_RATING_MIN}},
        {"rating": {"$gt": REVIEW_RATING_MAX}},
    ],
}

REVIEW_INVALID_DATE_FILTER: dict[str, Any] = {
    "date": {"$not": {"$type": "date"}}
}

REVIEW_INVALID_USER_FILTER: dict[str, Any] = {
    "user_id": {"$not": {"$regex": VALID_USER_ID_PATTERN}}
}

REVIEW_SUSPICIOUS_STRUCTURAL_COMMENT_FILTER: dict[str, Any] = {
    "source": {"$ne": "user"},
    "$or": [
        {"comment": {"$not": {"$type": "string"}}},
        {"comment": {"$regex": r"^\s*$"}},
        {"comment": {"$not": {"$regex": r"[A-Za-z0-9]"}}},
        {
            "$expr": {
                "$lt": [
                    {
                        "$cond": [
                            {"$eq": [{"$type": "$comment"}, "string"]},
                            {"$strLenCP": {"$trim": {"input": "$comment"}}},
                            0,
                        ]
                    },
                    SHORT_COMMENT_MAX_LEN,
                ]
            }
        },
    ],
}


# --- Validadores Python puros ---

def is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_strict_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_valid_movie_year(value: Any) -> bool:
    return is_strict_int(value) and MOVIE_YEAR_MIN <= value <= current_utc_year()


def is_valid_movie_runtime(value: Any) -> bool:
    return is_strict_int(value) and MOVIE_RUNTIME_MIN <= value <= MOVIE_RUNTIME_MAX


def is_valid_imdb_rating(value: Any) -> bool:
    return is_strict_number(value) and IMDB_RATING_MIN <= float(value) <= IMDB_RATING_MAX


def is_valid_imdb_votes(value: Any) -> bool:
    return is_strict_int(value) and value >= 0


def is_valid_review_rating(value: Any) -> bool:
    return is_strict_int(value) and REVIEW_RATING_MIN <= value <= REVIEW_RATING_MAX


def is_valid_genres_list(value: Any) -> bool:
    if not isinstance(value, list) or len(value) == 0:
        return False
    for item in value:
        if not isinstance(item, str) or not item or item != item.strip():
            return False
    return True


def is_valid_movie_title(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip()) and not _WHITESPACE_ANOMALY_RE.search(value)


def normalize_title_key(title: Any) -> str:
    if not isinstance(title, str):
        return ""
    return re.sub(r"\s+", " ", title.strip()).lower()


def detect_movie_violations(doc: dict[str, Any]) -> list[str]:
    """Devuelve las violaciones de contrato presentes en un documento de movies."""
    violations: list[str] = []
    if not is_valid_movie_title(doc.get("title")):
        violations.append("title_whitespace")
    if not is_valid_movie_year(doc.get("year")):
        violations.append("invalid_year")
    if not is_valid_movie_runtime(doc.get("runtime")):
        violations.append("invalid_runtime")
    if not is_valid_genres_list(doc.get("genres")):
        violations.append("invalid_genres")
    imdb = doc.get("imdb")
    imdb_rating = imdb.get("rating") if isinstance(imdb, dict) else None
    imdb_votes = imdb.get("votes") if isinstance(imdb, dict) else None
    if not is_valid_imdb_rating(imdb_rating):
        violations.append("invalid_imdb_rating")
    if not is_valid_imdb_votes(imdb_votes):
        violations.append("invalid_imdb_votes")
    return violations
