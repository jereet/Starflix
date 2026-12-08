"""Prompts y JSON Schemas de las etapas semánticas (D12: salida mínima).

En CPU, el costo dominante es la cantidad de tokens generados (~7,5 tokens/s con
`qwen2.5:1.5b` en un Ryzen 5 5500U). Por eso el modelo devuelve un único arreglo de
longitud exacta por lote: etiquetas de sentimiento para las reseñas, y etiquetas o
posiciones de candidatos para las películas. El código calcula el valor final y arma
las justificaciones de `/audit` a partir de esa clasificación del modelo.
"""

from typing import Any

MAX_COMMENT_CHARS = 400

# Etiqueta del modelo → calificación (None = sin opinión evaluable → baja de la reseña).
SENTIMENT_LABELS: dict[str, int | None] = {
    "muy positiva": 5,
    "positiva": 4,
    "mixta": 3,
    "negativa": 2,
    "muy negativa": 1,
    "sin opinión": None,
}

REVIEWS_SYSTEM = (
    "You are a sentiment analyst for movie reviews whose star rating was lost. "
    "For each numbered review return exactly one label, in the same order: "
    "'muy positiva' (enthusiastic praise, 5 stars), 'positiva' (liked it, 4 stars), "
    "'mixta' (mixed or lukewarm, 3 stars), 'negativa' (disliked it, 2 stars), "
    "'muy negativa' (strong rejection, 1 star), or 'sin opinión' when the text expresses "
    "no evaluable opinion (gibberish, placeholders like 'ok', 'idk', 'asdf', neutral facts). "
    "Answer only with JSON."
)

IMDB_SCALE_LABELS: tuple[str, ...] = ("escala 0-100", "irrecuperable")

IMDB_SYSTEM = (
    "You audit IMDb ratings, which must be between 0 and 10. Each numbered item shows a movie "
    "and an out-of-range rating. Return exactly one label per item, in the same order: "
    "'escala 0-100' when the value is plausibly the same rating written on a 0-100 scale "
    "(for example 84 means 8.4, 60 means 6.0), or 'irrecuperable' when it cannot be a rating "
    "on any scale (negative values, values above 100, or values like 14.5). Answer only with JSON."
)

YEARS_SYSTEM = (
    "You curate a movie catalog. Each numbered item shows a title and several candidate "
    "release years. Return, in the same order, the position (0-based) of the most plausible "
    "release year for that title among its candidates, or null if none is plausible. "
    "Answer only with JSON."
)


def reviews_schema(count: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "labels": {
                "type": "array",
                "items": {"type": "string", "enum": list(SENTIMENT_LABELS)},
                "minItems": count,
                "maxItems": count,
            }
        },
        "required": ["labels"],
    }


def imdb_schema(count: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "labels": {
                "type": "array",
                "items": {"type": "string", "enum": list(IMDB_SCALE_LABELS)},
                "minItems": count,
                "maxItems": count,
            }
        },
        "required": ["labels"],
    }


def years_schema(count: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "positions": {
                "type": "array",
                "items": {"type": ["integer", "null"], "minimum": 0, "maximum": 9},
                "minItems": count,
                "maxItems": count,
            }
        },
        "required": ["positions"],
    }


def render_reviews(items: list[dict[str, Any]]) -> str:
    lines = []
    for index, item in enumerate(items, start=1):
        comment = " ".join(str(item.get("comment") or "").split())[:MAX_COMMENT_CHARS]
        title = item.get("movie_title") or "?"
        lines.append(f"{index}. [{title}] {comment}")
    return "Reviews:\n" + "\n".join(lines)


def render_imdb(items: list[dict[str, Any]]) -> str:
    lines = [f"{i}. title={it['title']!r} rating={it['raw']!r}" for i, it in enumerate(items, start=1)]
    return "Items:\n" + "\n".join(lines)


def render_years(items: list[dict[str, Any]]) -> str:
    lines = [
        f"{i}. title={it['title']!r} raw={it['raw']!r} candidates={list(it['candidates'])}"
        for i, it in enumerate(items, start=1)
    ]
    return "Items:\n" + "\n".join(lines)
