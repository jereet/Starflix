"""Construcción de prompts y parseo estructurado 1:1 para traducciones con LLM."""

import json
import re
from collections.abc import Sequence
from typing import Any

from app.llm.base import LLMResponseError, TranslationOptions

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)

_LANGUAGE_NAMES: dict[str, str] = {
    "es": "español",
    "en": "inglés",
    "pt": "portugués",
    "fr": "francés",
    "de": "alemán",
    "it": "italiano",
}

_CONTENT_HINTS: dict[str, str] = {
    "synopsis": "sinopsis cinematográfica (tono descriptivo y natural para catálogo de cine)",
    "review": "reseñas de usuarios de cine (manteniendo tono, opinión y matices originales)",
    "generic": "textos de una plataforma de cine",
}


def language_display_name(code: str) -> str:
    normalized = code.strip().lower()
    return _LANGUAGE_NAMES.get(normalized, normalized)


def build_translation_prompt(
    texts: Sequence[str],
    target_language: str,
    options: TranslationOptions,
) -> str:
    """Genera el prompt estructurado en JSON para traducir un lote preservando orden e identidad."""
    target_label = f"{language_display_name(target_language)} ({target_language})"
    content_hint = _CONTENT_HINTS.get(options.content_type, _CONTENT_HINTS["generic"])

    rules = [
        f"Traduce cada elemento al idioma destino: {target_label}.",
        f"Tipo de contenido: {content_hint}.",
        (
            "Conserva intactos los nombres propios (actores, personajes, directores, "
            "estudios y lugares reales o ficticios) y los títulos originales de películas."
        ),
        (
            "Si un texto ya está redactado en el idioma destino o no requiere traducción, "
            "devuélvelo exactamente igual sin alterarlo."
        ),
        "No agregues comentarios, aclaraciones, comillas extra ni metadatos fuera del JSON.",
        (
            "Devuelve ÚNICAMENTE un objeto JSON válido con la estructura exacta: "
            '{"translations": [{"id": 0, "text": "..."}]}.'
        ),
        (
            "Respeta exactamente los mismos valores numéricos de 'id' y devuelve exactamente "
            f"{len(texts)} elementos."
        ),
    ]

    if options.source_language:
        src_label = f"{language_display_name(options.source_language)} ({options.source_language})"
        rules.append(f"Idioma de origen indicado: {src_label}.")

    if options.preserve_title and options.movie_title:
        rules.append(
            f"Título original de la película a conservar sin traducir si aparece: "
            f'"{options.movie_title}".'
        )

    items_payload = [{"id": index, "text": text} for index, text in enumerate(texts)]
    serialized_items = json.dumps(items_payload, ensure_ascii=False)
    rules_block = "\n".join(f"- {rule}" for rule in rules)

    return (
        "Eres un traductor profesional especializado en cine para la plataforma Starflix.\n"
        "Instrucciones obligatorias:\n"
        f"{rules_block}\n\n"
        "Textos de entrada (JSON):\n"
        f"{serialized_items}"
    )


def parse_translations_payload(raw_text: str, expected_count: int) -> list[str]:
    """Valida la salida JSON del LLM y garantiza correspondencia 1:1 en el orden original."""
    if expected_count <= 0:
        return []

    cleaned = _FENCE_RE.sub("", raw_text.strip())
    if not cleaned:
        raise LLMResponseError("El modelo devolvió una respuesta vacía.")

    try:
        parsed: Any = json.loads(cleaned)
    except ValueError as exc:
        raise LLMResponseError(
            f"La respuesta del modelo no es JSON válido: {cleaned[:120]!r}"
        ) from exc

    if isinstance(parsed, dict):
        items = parsed.get("translations")
    elif isinstance(parsed, list):
        items = parsed
    else:
        raise LLMResponseError("La estructura JSON de respuesta no contiene traducciones.")

    if not isinstance(items, list):
        raise LLMResponseError("El campo 'translations' debe ser una lista JSON.")

    if len(items) != expected_count:
        raise LLMResponseError(
            f"Cantidad de traducciones desalineada: esperadas {expected_count}, "
            f"recibidas {len(items)}."
        )

    ordered: dict[int, str] = {}
    for entry in items:
        if not isinstance(entry, dict):
            raise LLMResponseError("Cada elemento de 'translations' debe ser un objeto JSON.")
        raw_id = entry.get("id")
        if isinstance(raw_id, bool) or raw_id is None:
            raise LLMResponseError("Elemento sin identificador numérico válido.")
        try:
            idx = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise LLMResponseError(f"Identificador de traducción inválido: {raw_id!r}") from exc
        if idx < 0 or idx >= expected_count:
            raise LLMResponseError(f"Identificador fuera de rango: {idx}")
        if idx in ordered:
            raise LLMResponseError(f"Identificador duplicado en la respuesta: {idx}")

        translated = entry.get("text")
        if not isinstance(translated, str) or not translated.strip():
            raise LLMResponseError(f"Texto traducido faltante o vacío para id={idx}.")
        ordered[idx] = translated.strip()

    return [ordered[i] for i in range(expected_count)]
