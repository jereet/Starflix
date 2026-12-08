"""Prompts de las etapas semánticas (D13).

Las instrucciones y los datos viajan en un único mensaje de usuario, en modo JSON.
Cada ítem lleva un id local del lote (`"1"`, `"2"`, ...) en lugar del ObjectId, para
que el modelo no tenga que copiar identificadores largos; el orquestador los
traduce al validar la respuesta.
"""

import json
from typing import Any

MAX_COMMENT_CHARS = 600

REVIEWS_INSTRUCTIONS = (
    "You are a sentiment analyst. Each item is a movie review whose star rating was lost. "
    "Infer the integer rating from 1 (very negative) to 5 (very positive) that the author most "
    "likely gave, based only on the comment. Use action 'infer_rating' with the rating when the "
    "comment expresses an opinion. Use action 'remove_review' with rating null when it has no "
    "evaluable opinion (gibberish, placeholders like 'ok', 'idk', 'asdf', or neutral facts). "
    "Write each justification as one short sentence in Spanish. "
    'Answer only with a JSON array of objects {"id", "action", "rating", "justification"}, '
    "one per item, keeping the given ids."
)

YEARS_INSTRUCTIONS = (
    "You curate a movie catalog. Each item shows a title, a corrupted year value and several "
    "candidate release years. Choose the most plausible release year for that title among its "
    "candidates, or null if none is plausible. Write each justification as one short sentence "
    'in Spanish. Answer only with a JSON array of objects {"id", "year", "justification"}, '
    "one per item, keeping the given ids."
)


def build_reviews_prompt(comments: list[tuple[str, str | None, str]]) -> str:
    """`comments`: tuplas `(id_local, título, comentario)`."""
    items = [
        {"id": local_id, "movie": title or "?", "comment": " ".join(comment.split())[:MAX_COMMENT_CHARS]}
        for local_id, title, comment in comments
    ]
    return REVIEWS_INSTRUCTIONS + "\n\nItems:\n" + json.dumps(items, ensure_ascii=False)


def build_years_prompt(entries: list[tuple[str, str, Any, tuple[int, ...]]]) -> str:
    """`entries`: tuplas `(id_local, título, valor_crudo, candidatos)`."""
    items = [
        {"id": local_id, "title": title, "raw_year": raw, "candidates": list(candidates)}
        for local_id, title, raw, candidates in entries
    ]
    return YEARS_INSTRUCTIONS + "\n\nItems:\n" + json.dumps(items, ensure_ascii=False)


def decisions_by_id(answer: Any) -> dict[str, dict[str, Any]]:
    """Acepta `[...]` o `{"decisions": [...]}` y devuelve las decisiones indexadas por id."""
    if isinstance(answer, dict):
        answer = answer.get("decisions") or answer.get("items") or []
    if not isinstance(answer, list):
        return {}
    return {str(d.get("id")): d for d in answer if isinstance(d, dict) and d.get("id") is not None}
