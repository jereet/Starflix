"""Reglas puras y determinísticas de saneamiento de `reviews` (sin LLM ni MCP, D1)."""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

VALID_USER_ID_RE = re.compile(r"^usr_(000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$")
# Relleno sin contenido: palabras de prueba y tecleo al azar del dataset semilla.
JUNK_COMMENTS: frozenset[str] = frozenset({"none", "test", "1234", "asdf", "asdfghjkl"})
# Comentarios "sin opinión" (D14): el voto vale, el texto no aporta. Comparación con trim + lower.
NO_OPINION_COMMENTS: frozenset[str] = frozenset({"ok", "idk", "n/a", "no comment"})
# Valor con el que queda una reseña semilla clasificada: `null` no aparece en el dataset
# crudo, así que una re-ejecución lo reconoce como "ya clasificada" y no como basura.
CLEARED_COMMENT = None
_MISSING = object()
_ALNUM_RE = re.compile(r"[A-Za-z0-9]")
_ISO_DAY_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
_DMY_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_EPOCH_SECONDS_LIMIT = 10**11  # por debajo se interpreta como segundos, por encima como ms


def is_valid_user_id(value: Any) -> bool:
    return isinstance(value, str) and bool(VALID_USER_ID_RE.match(value))


def is_junk_comment(value: Any) -> bool:
    """Comentarios de relleno del dataset: vacíos, sin alfanuméricos, `none` o `test`.

    `None` es el valor vaciado por la clasificación de comentarios sin opinión (D14) y no
    cuenta como basura; un comentario ausente o que no es texto sí.
    """
    if value is CLEARED_COMMENT:
        return False
    if not isinstance(value, str):
        return True
    text = value.strip()
    return not text or not _ALNUM_RE.search(text) or text.lower() in JUNK_COMMENTS


def is_no_opinion_comment(value: Any) -> bool:
    """Comentarios que no expresan opinión (`ok`, `idk`, `n/a`, `no comment`), D14."""
    return isinstance(value, str) and value.strip().lower() in NO_OPINION_COMMENTS


def to_iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class DateOutcome:
    action: Literal["ok", "set", "remove"]
    after_iso: str | None = None
    reason: str = ""


def _parse_iso(text: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _from_epoch(value: float) -> datetime | None:
    seconds = value if abs(value) < _EPOCH_SECONDS_LIMIT else value / 1000.0
    try:
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def normalize_review_date(raw: Any, now: datetime) -> DateOutcome:
    """D4: fechas reconocibles y no futuras → `Date`; no interpretables o futuras → baja."""
    is_bson_date = isinstance(raw, dict) and "$date" in raw
    moment: datetime | None = None
    reason = ""

    if is_bson_date:
        inner = raw["$date"]
        if isinstance(inner, dict) and "$numberLong" in inner:
            moment = _from_epoch(int(inner["$numberLong"]))
        elif isinstance(inner, str):
            moment = _parse_iso(inner)
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        moment = _from_epoch(float(raw))
        reason = "Fecha almacenada como epoch; se convirtió a fecha ISO."
    elif isinstance(raw, str):
        text = raw.strip()
        iso_day = _ISO_DAY_RE.match(text)
        dmy = _DMY_RE.match(text)
        if iso_day:
            moment = _safe_date(int(iso_day[1]), int(iso_day[2]), int(iso_day[3]))
            reason = "Fecha como texto YYYY-MM-DD; se convirtió a fecha ISO."
        elif dmy:
            moment = _safe_date(int(dmy[3]), int(dmy[2]), int(dmy[1]))
            reason = "Fecha como texto DD/MM/YYYY; se convirtió a fecha ISO."
        else:
            moment = _parse_iso(text)
            reason = "Fecha como texto ISO; se convirtió a fecha ISO."

    if moment is None:
        return DateOutcome("remove", reason="Fecha no interpretable; se elimina la reseña sin inventar una fecha.")
    if moment > now:
        return DateOutcome("remove", reason="Fecha posterior al momento de la curación; se elimina la reseña.")
    if is_bson_date:
        return DateOutcome("ok")
    return DateOutcome("set", after_iso=to_iso(moment), reason=reason)


def _safe_date(year: int, month: int, day: int) -> datetime | None:
    try:
        return datetime(year, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None


@dataclass(frozen=True)
class RatingOutcome:
    action: Literal["ok", "set"]
    after: int | None = None
    reason: str = ""

    def after_rating(self, raw: Any) -> Any:
        """Rating resultante: el original si no cambia, el corregido si cambia."""
        return raw if self.action == "ok" else self.after


def normalize_review_rating(raw: Any) -> RatingOutcome:
    """D3: texto `"1".."5"` → entero; fuera de rango → `null` para inferirlo con el LLM."""
    if raw is None:
        return RatingOutcome("ok")
    if isinstance(raw, int) and not isinstance(raw, bool):
        if 1 <= raw <= 5:
            return RatingOutcome("ok")
        return RatingOutcome("set", None, "Calificación fuera de 1–5; se anula para inferirla con el LLM.")
    if isinstance(raw, float) and raw.is_integer() and 1 <= raw <= 5:
        return RatingOutcome("set", int(raw), "Calificación almacenada como decimal.")
    if isinstance(raw, str) and raw.strip().isdigit() and 1 <= int(raw.strip()) <= 5:
        return RatingOutcome("set", int(raw.strip()), "Calificación almacenada como texto.")
    return RatingOutcome("set", None, "Calificación no válida; se anula para inferirla con el LLM.")


# --- evaluación de una reseña completa ---

@dataclass(frozen=True)
class ReviewChange:
    anomaly_type: str
    field: str
    before: Any
    after: Any
    reason: str


@dataclass
class ReviewEvaluation:
    review_id: str
    movie_id: str
    user_id: Any
    removal: ReviewChange | None = None
    changes: list[ReviewChange] = field(default_factory=list)
    rating_after: Any = None

    def to_patch(self) -> dict[str, Any] | None:
        if self.removal is not None or not self.changes:
            return None
        patch: dict[str, Any] = {"id": self.review_id}
        for change in self.changes:
            if change.field == "date":
                patch["dateIso"] = change.after["$date"]
            elif change.field == "movie_id":
                patch["movieId"] = change.after
            else:
                patch[change.field] = change.after
        return patch


def _oid(value: Any) -> str:
    return str(value.get("$oid")) if isinstance(value, dict) else str(value)


def resolve_canonical(
    movie_id: str, redirects: dict[str, str], movie_ids: set[str]
) -> str | None:
    """Sigue `copia → canónica` (D2) hasta una película vigente; `None` si no hay destino válido."""
    seen: set[str] = set()
    current = movie_id
    while current in redirects and current not in seen:
        seen.add(current)
        current = redirects[current]
        if current in movie_ids:
            return current
    return None


def evaluate_review(
    raw: dict[str, Any],
    movie_ids: set[str],
    now: datetime,
    redirects: dict[str, str] | None = None,
) -> ReviewEvaluation:
    """Aplica las reglas en orden de precedencia: las bajas cortan la evaluación.

    `redirects` mapea cada película en cuarentena a su canónica (D2): las reseñas de una
    copia duplicada se reasignan en lugar de eliminarse como huérfanas.
    """
    evaluation = ReviewEvaluation(
        review_id=_oid(raw.get("_id")),
        movie_id=_oid(raw.get("movie_id")),
        user_id=raw.get("user_id"),
        rating_after=raw.get("rating"),
    )

    if evaluation.movie_id not in movie_ids:
        canonical = resolve_canonical(evaluation.movie_id, redirects or {}, movie_ids)
        if canonical is None:
            evaluation.removal = ReviewChange(
                "orphan_review", "movie_id", raw.get("movie_id"), None,
                "La reseña referencia una película inexistente en el catálogo.",
            )
            return evaluation
        evaluation.changes.append(
            ReviewChange(
                "duplicate_movie_review", "movie_id", evaluation.movie_id, canonical,
                f"La película {evaluation.movie_id} era un duplicado en cuarentena; "
                f"la reseña se reasignó a la película canónica {canonical}.",
            )
        )
        evaluation.movie_id = canonical
    if not is_valid_user_id(raw.get("user_id")):
        evaluation.removal = ReviewChange(
            "invalid_review_user", "user_id", raw.get("user_id"), None,
            "Usuario fuera de usr_0001–usr_2000 (placeholder anónimo); se elimina la reseña.",
        )
        return evaluation
    is_seed = raw.get("source") != "user"
    if is_seed and is_junk_comment(raw.get("comment", _MISSING)):
        evaluation.removal = ReviewChange(
            "spam_review", "comment", raw.get("comment"), None,
            "Comentario vacío o de relleno sin contenido útil.",
        )
        return evaluation
    if is_seed and is_no_opinion_comment(raw.get("comment")):
        if normalize_review_rating(raw.get("rating")).after_rating(raw.get("rating")) is None:
            evaluation.removal = ReviewChange(
                "spam_review", "comment", raw.get("comment"), None,
                "Comentario sin opinión y sin calificación válida: no hay texto para inferirla; "
                "se elimina la reseña.",
            )
            return evaluation
        evaluation.changes.append(
            ReviewChange(
                "spam_review", "comment", raw.get("comment"), CLEARED_COMMENT,
                "Comentario sin opinión; se conserva el voto y se vacía el comentario.",
            )
        )

    date_outcome = normalize_review_date(raw.get("date"), now)
    if date_outcome.action == "remove":
        evaluation.removal = ReviewChange(
            "invalid_date", "date", raw.get("date"), None, date_outcome.reason
        )
        return evaluation
    if date_outcome.action == "set":
        evaluation.changes.append(
            ReviewChange(
                "invalid_date", "date", raw.get("date"),
                {"$date": date_outcome.after_iso}, date_outcome.reason,
            )
        )

    rating_outcome = normalize_review_rating(raw.get("rating"))
    if rating_outcome.action == "set":
        evaluation.changes.append(
            ReviewChange(
                "invalid_review_rating", "rating", raw.get("rating"), rating_outcome.after,
                rating_outcome.reason,
            )
        )
        evaluation.rating_after = rating_outcome.after
    return evaluation


# --- votos duplicados ---

def _date_sort_key(raw: Any) -> str:
    if isinstance(raw, dict) and isinstance(raw.get("$date"), str):
        return raw["$date"]
    return ""


def pick_surviving_vote(group: list[dict[str, Any]]) -> dict[str, Any]:
    """Regla determinística: rating válido sobre nulo → fecha más reciente →
    comentario más largo → `_id` mayor."""
    def key(raw: dict[str, Any]) -> tuple[int, str, int, str]:
        rating = raw.get("rating")
        has_rating = int(isinstance(rating, int) and not isinstance(rating, bool) and 1 <= rating <= 5)
        comment = raw.get("comment") if isinstance(raw.get("comment"), str) else ""
        return has_rating, _date_sort_key(raw.get("date")), len(comment.strip()), _oid(raw.get("_id"))

    return max(group, key=key)
