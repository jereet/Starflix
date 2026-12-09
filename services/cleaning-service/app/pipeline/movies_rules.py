"""Reglas puras y determinísticas de normalización de `movies`.

Cada regla recibe el valor crudo (Extended JSON relaxed, tal como lo entrega
`rawMoviesBatch`) y devuelve un `FieldOutcome`:

- `ok`: el valor ya cumple el contrato y no se toca.
- `set`: se corrige al valor `after` (puede ser `None` cuando el dato es irrecuperable).
- `defer`: el caso es ambiguo y se delega a la etapa semántica (LLM vía Repository MCP).

Los rangos replican los validadores de `repository` (`app/mcp/contract_checks.py`) para
que, tras la curación, el diagnóstico de `get_curation_snapshot()` sea coherente.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

MOVIE_YEAR_MIN = 1888
MOVIE_RUNTIME_MIN = 1
MOVIE_RUNTIME_MAX = 600
IMDB_RATING_MIN = 0.0
IMDB_RATING_MAX = 10.0

ANOMALY_BY_FIELD: dict[str, str] = {
    "title": "title_whitespace",
    "year": "invalid_year",
    "runtime": "invalid_runtime",
    "genres": "invalid_genres",
    "imdb.rating": "invalid_imdb_rating",
    "imdb.votes": "invalid_imdb_rating",
}

YEAR_TOKEN_RE = re.compile(r"(?<!\d)(\d{4})(?!\d)")
_GENRE_SPLIT_RE = re.compile(r"\s*[,/|;]\s*")
_RUNTIME_HM_RE = re.compile(r"^(?:(\d+)\s*h(?:ours?|rs?)?)?\s*(?:(\d+)\s*m(?:in(?:utes?|s)?)?)?$")
_RUNTIME_MIN_RE = re.compile(r"^(\d+)\s*(?:m|min|mins|minutes?)?$")
_NUMERIC_RE = re.compile(r"^-?\d+(?:\.\d+)?$")

Action = Literal["ok", "set", "defer"]


@dataclass(frozen=True)
class FieldOutcome:
    action: Action
    after: Any = None
    reason: str = ""
    candidates: tuple[int, ...] = ()


OK = FieldOutcome("ok")


def _set(after: Any, reason: str) -> FieldOutcome:
    return FieldOutcome("set", after=after, reason=reason)


def is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def normalize_title_key(title: Any) -> str:
    """Clave de comparación de títulos: trim, espacios colapsados y minúsculas."""
    if not isinstance(title, str):
        return ""
    return re.sub(r"\s+", " ", title.strip()).lower()


def extract_date_year(raw: Any) -> int | None:
    """Obtiene el año de un `$date` Extended JSON (por ejemplo `released`)."""
    if isinstance(raw, dict):
        raw = raw.get("$date")
    if isinstance(raw, dict):
        raw = raw.get("$numberLong")
        if raw is None:
            return None
        try:
            return datetime.fromtimestamp(int(raw) / 1000, tz=timezone.utc).year
        except (ValueError, OverflowError, OSError):
            return None
    if isinstance(raw, str) and len(raw) >= 4 and raw[:4].isdigit():
        return int(raw[:4])
    return None


def current_year() -> int:
    """Año en curso (UTC): máximo válido de `year`, igual que en `repository`.

    Se evalúa en cada llamada para no fijar el rango al importar el módulo.
    """
    return datetime.now(timezone.utc).year


def is_valid_year(value: int) -> bool:
    return MOVIE_YEAR_MIN <= value <= current_year()


def year_candidates(text: str) -> tuple[int, ...]:
    """Años válidos (sin repetir, en orden de aparición) presentes en un texto."""
    return tuple(dict.fromkeys(int(tok) for tok in YEAR_TOKEN_RE.findall(text) if is_valid_year(int(tok))))


# --- title ---

def normalize_title(raw: Any) -> FieldOutcome:
    if not isinstance(raw, str):
        return OK
    cleaned = re.sub(r"\s+", " ", raw.strip())
    if cleaned == raw or not cleaned:
        return OK
    return _set(cleaned, "Espacios al inicio, al final o repetidos en el título.")


# --- year ---

def normalize_year(raw: Any, released_year: int | None) -> FieldOutcome:
    """Normaliza `year` priorizando el año de `released` como evidencia objetiva."""
    if raw is None:
        return OK
    if is_strict_int(raw):
        if is_valid_year(raw):
            return OK
        return _year_from_out_of_range(raw, raw, released_year)
    if isinstance(raw, float) and raw.is_integer():
        value = int(raw)
        if is_valid_year(value):
            return _set(value, "Año numérico almacenado como decimal.")
        return _year_from_out_of_range(raw, value, released_year)
    if not isinstance(raw, str):
        return _set(None, "Año con tipo no reconocible; se marca como no disponible.")

    text = raw.strip()
    if re.fullmatch(r"-?\d+", text):
        value = int(text)
        if is_valid_year(value):
            return _set(value, "Año almacenado como texto numérico.")
        return _year_from_out_of_range(raw, value, released_year)

    candidates = year_candidates(text)
    if len(candidates) == 1:
        return _set(candidates[0], "Año con caracteres espurios; se extrajo el único año válido.")
    if len(candidates) > 1:
        if released_year in candidates:
            return _set(
                released_year,
                "Año con varios candidatos; se eligió el que coincide con la fecha de estreno.",
            )
        return FieldOutcome(
            "defer",
            reason="Año con varios candidatos sin evidencia determinística.",
            candidates=candidates,
        )
    if released_year is not None and is_valid_year(released_year):
        return _set(released_year, "Año irreconocible; se tomó el año de la fecha de estreno.")
    return _set(None, "Año irreconocible y sin fecha de estreno; se marca como no disponible.")


def _year_from_out_of_range(raw: Any, value: int, released_year: int | None) -> FieldOutcome:
    if released_year is not None and is_valid_year(released_year):
        return _set(released_year, "Año fuera de rango; se tomó el año de la fecha de estreno.")
    if is_valid_year(abs(value)):
        return _set(abs(value), "Año con signo espurio; se conservó su valor absoluto.")
    return _set(None, "Año fuera de rango sin evidencia para corregirlo; se marca como no disponible.")


# --- runtime ---

def normalize_runtime(raw: Any) -> FieldOutcome:
    if raw is None:
        return OK
    if is_strict_int(raw):
        if MOVIE_RUNTIME_MIN <= raw <= MOVIE_RUNTIME_MAX:
            return OK
        return _runtime_from_number(raw)
    if isinstance(raw, float):
        return _runtime_from_number(round(raw), decimal=True)
    if not isinstance(raw, str):
        return _set(None, "Duración con tipo no reconocible; se marca como no disponible.")

    text = raw.strip().lower()
    match = _RUNTIME_MIN_RE.match(text)
    if match:
        minutes = int(match.group(1))
        if MOVIE_RUNTIME_MIN <= minutes <= MOVIE_RUNTIME_MAX:
            reason = (
                "Duración almacenada como texto numérico."
                if text.isdigit()
                else "Duración con unidad textual; se convirtió a minutos."
            )
            return _set(minutes, reason)
        return _set(None, "Duración textual fuera del rango 1–600 minutos; se marca como no disponible.")
    match = _RUNTIME_HM_RE.match(text)
    if match and (match.group(1) or match.group(2)):
        minutes = int(match.group(1) or 0) * 60 + int(match.group(2) or 0)
        if MOVIE_RUNTIME_MIN <= minutes <= MOVIE_RUNTIME_MAX:
            return _set(minutes, "Duración en horas y minutos; se convirtió a minutos.")
    return _set(None, "Duración textual no interpretable; se marca como no disponible.")


def _runtime_from_number(value: int, decimal: bool = False) -> FieldOutcome:
    if MOVIE_RUNTIME_MIN <= value <= MOVIE_RUNTIME_MAX:
        return _set(value, "Duración almacenada como decimal; se redondeó a minutos." if decimal else "")
    if value < 0 and MOVIE_RUNTIME_MIN <= -value <= MOVIE_RUNTIME_MAX:
        return _set(-value, "Duración negativa; se conservó su valor absoluto.")
    return _set(None, "Duración fuera del rango 1–600 minutos; se marca como no disponible.")


# --- genres ---

def _clean_genre_list(items: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in items:
        genre = re.sub(r"\s+", " ", item.strip())
        if genre and genre not in cleaned:
            cleaned.append(genre)
    return cleaned


def normalize_genres(raw: Any) -> FieldOutcome:
    if raw is None:
        return OK
    if isinstance(raw, str):
        genres = _clean_genre_list(_GENRE_SPLIT_RE.split(raw))
        if not genres:
            return _set(None, "Géneros vacíos; se marcan como no disponibles.")
        return _set(genres, "Géneros como cadena delimitada; se convirtieron a lista.")
    if isinstance(raw, list):
        if not all(isinstance(item, str) for item in raw):
            genres = _clean_genre_list([str(item) for item in raw if isinstance(item, str)])
            return _set(genres or None, "Géneros con elementos no textuales; se descartaron.")
        genres = _clean_genre_list(raw)
        if genres == raw:
            return OK
        return _set(genres or None, "Géneros con espacios espurios o repetidos; se normalizaron.")
    return _set(None, "Géneros con tipo no reconocible; se marcan como no disponibles.")


# --- imdb ---

def _imdb_out_of_range(value: float) -> FieldOutcome:
    """Fuera de 0..10: `(10, 100]` es la misma nota en escala 0-100; el resto es irrecuperable."""
    if 10 < value <= 100:
        return _set(round(value / 10, 1), "Rating de IMDb en escala 0-100; se reescaló a 0-10.")
    return _set(None, "Rating de IMDb negativo o mayor a 100; se marca como no disponible.")


def normalize_imdb_rating(raw: Any) -> FieldOutcome:
    if raw is None:
        return OK
    if is_number(raw):
        if IMDB_RATING_MIN <= float(raw) <= IMDB_RATING_MAX:
            return OK
        return _imdb_out_of_range(float(raw))
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return _set(None, "Rating de IMDb vacío; se marca como no disponible.")
        if _NUMERIC_RE.match(text):
            value = float(text)
            if IMDB_RATING_MIN <= value <= IMDB_RATING_MAX:
                return _set(value, "Rating de IMDb almacenado como texto numérico.")
            return _imdb_out_of_range(value)
    return _set(None, "Rating de IMDb no interpretable; se marca como no disponible.")


def normalize_imdb_votes(raw: Any) -> FieldOutcome:
    if raw is None:
        return OK
    if is_strict_int(raw):
        return OK if raw >= 0 else _set(None, "Votos de IMDb negativos; se marcan como no disponibles.")
    if isinstance(raw, float) and raw.is_integer() and raw >= 0:
        return _set(int(raw), "Votos de IMDb almacenados como decimal.")
    if isinstance(raw, str):
        text = raw.strip().replace(",", "").replace(".", "")
        if not text:
            return _set(None, "Votos de IMDb vacíos; se marcan como no disponibles.")
        if text.isdigit():
            return _set(int(text), "Votos de IMDb como texto con separador de miles.")
    return _set(None, "Votos de IMDb no interpretables; se marcan como no disponibles.")


# --- evaluación de un documento completo ---

@dataclass
class FieldChange:
    field: str
    before: Any
    after: Any
    reason: str

    @property
    def anomaly_type(self) -> str:
        return ANOMALY_BY_FIELD[self.field]


@dataclass
class MovieEvaluation:
    movie_id: str
    label: str
    changes: list[FieldChange] = field(default_factory=list)
    deferred: list[str] = field(default_factory=list)

    def to_patch(self) -> dict[str, Any] | None:
        """Construye el `MovieCurationPatchInput` de repository para los cambios."""
        if not self.changes:
            return None
        patch: dict[str, Any] = {"id": self.movie_id}
        imdb: dict[str, Any] = {}
        for change in self.changes:
            if change.field.startswith("imdb."):
                imdb[change.field.split(".", 1)[1]] = change.after
            else:
                patch[change.field] = change.after
        if imdb:
            patch["imdb"] = imdb
        return patch


def movie_id_of(raw: dict[str, Any]) -> str:
    oid = raw.get("_id")
    return str(oid.get("$oid")) if isinstance(oid, dict) else str(oid)


def evaluate_movie(raw: dict[str, Any]) -> MovieEvaluation:
    title = raw.get("title")
    evaluation = MovieEvaluation(
        movie_id=movie_id_of(raw),
        label=re.sub(r"\s+", " ", title.strip()) if isinstance(title, str) else "",
    )
    imdb = raw.get("imdb") if isinstance(raw.get("imdb"), dict) else {}
    released_year = extract_date_year(raw.get("released"))

    checks: list[tuple[str, Any, FieldOutcome]] = [
        ("title", title, normalize_title(title)),
        ("year", raw.get("year"), normalize_year(raw.get("year"), released_year)),
        ("runtime", raw.get("runtime"), normalize_runtime(raw.get("runtime"))),
        ("genres", raw.get("genres"), normalize_genres(raw.get("genres"))),
        ("imdb.rating", imdb.get("rating"), normalize_imdb_rating(imdb.get("rating"))),
        ("imdb.votes", imdb.get("votes"), normalize_imdb_votes(imdb.get("votes"))),
    ]
    for field_name, before, outcome in checks:
        if outcome.action == "set":
            evaluation.changes.append(FieldChange(field_name, before, outcome.after, outcome.reason))
        elif outcome.action == "defer":
            evaluation.deferred.append(field_name)
    return evaluation


# --- duplicados ---

_COMPLETENESS_FIELDS: tuple[str, ...] = (
    "plot",
    "fullplot",
    "poster",
    "released",
    "directors",
    "cast",
    "writers",
    "genres",
    "runtime",
    "year",
    "languages",
    "countries",
    "rated",
    "metacritic",
    "tomatoes",
)


def _has_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (str, list, dict)):
        return len(value) > 0
    return True


def duplicate_key(raw: dict[str, Any]) -> tuple[str, Any] | None:
    """Clave `(título normalizado, año)`, la misma que usa el diagnóstico de repository."""
    title_key = normalize_title_key(raw.get("title"))
    if not title_key:
        return None
    year = raw.get("year")
    return (title_key, year if is_strict_int(year) or year is None else str(year))


def completeness_score(raw: dict[str, Any]) -> tuple[int, int]:
    """Puntaje para elegir la versión canónica: campos presentes y votos de IMDb."""
    present = sum(1 for name in _COMPLETENESS_FIELDS if _has_value(raw.get(name)))
    imdb = raw.get("imdb") if isinstance(raw.get("imdb"), dict) else {}
    votes = imdb.get("votes")
    return present, votes if is_strict_int(votes) else 0


def pick_canonical(group: list[dict[str, Any]]) -> dict[str, Any]:
    """Mayor completitud, luego más votos y, ante empate, el `_id` menor."""
    return min(
        group,
        key=lambda raw: (
            -completeness_score(raw)[0],
            -completeness_score(raw)[1],
            movie_id_of(raw),
        ),
    )
