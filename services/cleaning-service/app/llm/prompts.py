"""Prompts y JSON Schemas de las etapas semánticas.

Los prompts van en inglés porque el dataset está en inglés y los modelos chicos
siguen mejor las instrucciones en ese idioma; las justificaciones se piden en
español porque se muestran en `/audit`.
"""

import json
from typing import Any

MOVIES_SYSTEM = (
    "You are a data-quality assistant curating a movie catalog. "
    "For each item you receive an invalid field value and must decide the corrected value. "
    "Rules: "
    "(1) field 'imdb_rating' must be a number between 0 and 10. If the raw value is a scale "
    "mistake (e.g. 84 on a 0-100 scale means 8.4, 60 means 6.0) return the rescaled value; "
    "if it cannot be recovered (negative, or not a plausible rescale) return null. "
    "(2) field 'year' must be one of the provided candidates; choose the most plausible "
    "release year for the title, or null if none is plausible. "
    "Answer only with JSON. Write each justification as one short sentence in Spanish."
)

MOVIES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "value": {"type": ["number", "null"]},
                    "justification": {"type": "string"},
                },
                "required": ["id", "value", "justification"],
            },
        }
    },
    "required": ["decisions"],
}

REVIEWS_SYSTEM = (
    "You are a sentiment analyst. Each item is a movie review whose star rating was lost. "
    "Infer the integer rating from 1 (very negative) to 5 (very positive) that the author "
    "most likely gave, based only on the comment. "
    "Use action 'infer_rating' with the rating when the comment expresses an opinion. "
    "Use action 'remove_review' with rating null when the comment has no evaluable opinion "
    "(gibberish, neutral facts, placeholders like 'ok', 'idk', 'asdf'). "
    "Return a confidence between 0 and 1. "
    "Answer only with JSON. Write each justification as one short sentence in Spanish."
)

REVIEWS_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "decisions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "action": {"type": "string", "enum": ["infer_rating", "remove_review"]},
                    "rating": {"type": ["integer", "null"], "minimum": 1, "maximum": 5},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "justification": {"type": "string"},
                },
                "required": ["id", "action", "rating", "confidence", "justification"],
            },
        }
    },
    "required": ["decisions"],
}


def render_items(items: list[dict[str, Any]]) -> str:
    """Serializa el micro-lote como JSON compacto para el mensaje de usuario."""
    return "Items:\n" + json.dumps(items, ensure_ascii=False)
