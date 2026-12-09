"""Schemas Pydantic v2 para los contratos de traducción de ai-service."""

import re
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator, model_validator

_PRIMARY_LANG_RE = re.compile(r"^[a-z]{2,3}$")


def normalize_language_code(raw: str) -> str:
    """Normaliza un código de idioma (p. ej. 'es-AR' o 'PT_BR') a su subetiqueta base ISO 639-1."""
    cleaned = raw.strip().lower().replace("_", "-")
    if not cleaned:
        raise ValueError("El idioma no puede estar vacío.")
    primary = cleaned.split("-", 1)[0]
    if not _PRIMARY_LANG_RE.match(primary):
        raise ValueError(f"El código de idioma '{raw.strip()}' no tiene un formato válido.")
    return primary


class TranslateRequest(BaseModel):
    """Payload de entrada para POST /internal/ai/translate (compatible con api-gateway)."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    text: str | None = None
    texts: list[str] | None = None
    target_language: str = Field(
        validation_alias=AliasChoices("targetLanguage", "target_language", "language"),
    )
    source_language: str | None = Field(
        default=None,
        validation_alias=AliasChoices("sourceLanguage", "source_language"),
    )
    content_type: Literal["synopsis", "review", "generic"] = Field(
        default="generic",
        validation_alias=AliasChoices("contentType", "content_type"),
    )
    movie_title: str | None = Field(
        default=None,
        validation_alias=AliasChoices("movieTitle", "movie_title"),
    )
    preserve_title: bool = Field(
        default=True,
        validation_alias=AliasChoices("preserveTitle", "preserve_title"),
    )

    @field_validator("target_language")
    @classmethod
    def validate_target_language(cls, value: str) -> str:
        return normalize_language_code(value)

    @field_validator("source_language")
    @classmethod
    def validate_source_language(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return normalize_language_code(value)

    @field_validator("movie_title")
    @classmethod
    def normalize_movie_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_text_input(self) -> "TranslateRequest":
        has_text = self.text is not None
        has_texts = self.texts is not None

        if has_text and has_texts:
            raise ValueError("Debe enviar 'text' o 'texts', pero no ambos simultáneamente.")
        if not has_text and not has_texts:
            raise ValueError("Debe enviar al menos un texto no vacío en 'text' o 'texts'.")

        if self.text is not None:
            cleaned = self.text.strip()
            if not cleaned:
                raise ValueError("El campo 'text' no puede estar vacío.")
            self.text = cleaned
        elif self.texts is not None:
            if len(self.texts) == 0:
                raise ValueError("El campo 'texts' debe contener al menos un elemento.")
            normalized_items: list[str] = []
            for item in self.texts:
                cleaned = item.strip()
                if not cleaned:
                    raise ValueError("Todos los elementos de 'texts' deben ser cadenas no vacías.")
                normalized_items.append(cleaned)
            self.texts = normalized_items

        return self

    @property
    def is_batch(self) -> bool:
        return self.texts is not None

    @property
    def items(self) -> list[str]:
        if self.texts is not None:
            return self.texts
        assert self.text is not None
        return [self.text]


class TranslateSingleResponse(BaseModel):
    """Respuesta de POST /internal/ai/translate cuando se solicita un texto individual."""

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    translated_text: str = Field(serialization_alias="translatedText")
    target_language: str = Field(serialization_alias="targetLanguage")
    cached: bool
    model: str


class TranslatedItem(BaseModel):
    """Elemento individual dentro de una respuesta de traducción por lote."""

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    translated_text: str = Field(serialization_alias="translatedText")
    cached: bool


class TranslateBatchResponse(BaseModel):
    """Respuesta de POST /internal/ai/translate cuando se solicita un lote de textos."""

    model_config = ConfigDict(populate_by_name=True, serialize_by_alias=True)

    translations: list[TranslatedItem]
    target_language: str = Field(serialization_alias="targetLanguage")
    cached_count: int = Field(serialization_alias="cachedCount")
    model: str
