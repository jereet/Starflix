"""Adaptadores desacoplados de proveedores LLM y factory de construcción."""

from app.config import Settings
from app.llm.base import ContentType, LLMResponseError, TranslationOptions, TranslationProvider
from app.llm.gemini import GeminiTranslationProvider
from app.llm.mock import MockTranslationProvider


def build_translation_provider(settings: Settings) -> TranslationProvider:
    """Construye el proveedor LLM configurado en LLM_PROVIDER."""
    if settings.llm_provider == "mock":
        return MockTranslationProvider(model=settings.ai_llm_model)
    return GeminiTranslationProvider(settings)


__all__ = [
    "ContentType",
    "GeminiTranslationProvider",
    "LLMResponseError",
    "MockTranslationProvider",
    "TranslationOptions",
    "TranslationProvider",
    "build_translation_provider",
]
