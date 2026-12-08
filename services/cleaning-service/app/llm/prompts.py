"""Prompts y JSON Schemas de las etapas semánticas (D12: salida mínima).

En CPU, el costo dominante es la cantidad de tokens generados (~7,5 tokens/s con
`qwen2.5:1.5b` en un Ryzen 5 5500U). Por eso el modelo devuelve un único arreglo de
longitud exacta por lote: etiquetas de sentimiento de un enum para las reseñas y
valores numéricos para las películas. Las justificaciones de `/audit` se arman a
partir de esa clasificación del modelo.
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

MOVIES_SYSTEM = (
    "You curate a movie catalog. For each numbered item return exactly one value, in the "
    "same order. For field imdb_rating the value must be between 0 and 10: if the raw value "
    "is a scale mistake (84 on a 0-100 scale means 8.4, 60 means 6.0) return the rescaled "
    "number, otherwise null. For field year return the most plausible release year among the "
    "candidates for that title, or null. Answer only with JSON."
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


def movies_schema(count: int) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "values": {
                "type": "array",
                "items": {"type": ["number", "null"]},
                "minItems": count,
                "maxItems": count,
            }
        },
        "required": ["values"],
    }


def render_reviews(items: list[dict[str, Any]]) -> str:
    lines = []
    for index, item in enumerate(items, start=1):
        comment = " ".join(str(item.get("comment") or "").split())[:MAX_COMMENT_CHARS]
        title = item.get("movie_title") or "?"
        lines.append(f"{index}. [{title}] {comment}")
    return "Reviews:\n" + "\n".join(lines)


def render_movies(items: list[dict[str, Any]]) -> str:
    lines = []
    for index, item in enumerate(items, start=1):
        line = f"{index}. title={item['title']!r} field={item['field']} raw={item['raw']!r}"
        if item.get("candidates"):
            line += f" candidates={list(item['candidates'])}"
        lines.append(line)
    return "Items:\n" + "\n".join(lines)
