"""Configuración de ai-service cargada y validada desde variables de entorno."""

import re
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LANG_CODE_RE = re.compile(r"^[a-z]{2,3}$")


class Settings(BaseSettings):
    """Configuración del microservicio ai-service."""

    model_config = SettingsConfigDict(
        env_prefix="",
        extra="ignore",
        populate_by_name=True,
    )

    # Servidor HTTP
    host: str = "0.0.0.0"
    port: int = Field(default=3005, ge=1, le=65535)
    log_level: Literal["debug", "info", "warn", "warning", "error"] = "info"

    # Cliente GraphQL hacia repository (Regla #4: nunca acceso directo a MongoDB)
    repository_mode: Literal["graphql", "mock"] = "graphql"
    repository_url: str = "http://repository:8000"
    repository_timeout_ms: int = Field(default=5000, ge=500, le=60000)

    # Proveedor LLM desacoplado (Gemini / Gemma 4 o mock offline)
    llm_provider: Literal["gemini", "mock"] = Field(
        default="gemini",
        validation_alias=AliasChoices("AI_LLM_PROVIDER", "LLM_PROVIDER"),
    )
    gemini_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_api_key: SecretStr = SecretStr("")
    ai_llm_model: str = Field(
        default="gemma-4-26b-a4b-it",
        validation_alias=AliasChoices("AI_LLM_MODEL", "LLM_MODEL"),
    )
    ai_llm_timeout_ms: int = Field(default=15000, ge=1000, le=60000)
    ai_llm_max_attempts: int = Field(default=3, ge=1, le=5)
    ai_llm_backoff_cap_s: float = Field(default=4.0, ge=0.0, le=15.0)
    ai_llm_max_batch_size: int = Field(default=20, ge=1, le=100)
    ai_max_text_length: int = Field(default=4000, ge=1, le=20000)

    # Idiomas soportados (códigos ISO 639-1 separados por coma)
    ai_supported_languages: str = "es,en,pt,fr,de,it"

    @field_validator("log_level", "repository_mode", "llm_provider", mode="before")
    @classmethod
    def normalize_lower(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("repository_url", "gemini_url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("La URL debe comenzar con http:// o https://")
        return cleaned

    @field_validator("ai_llm_model")
    @classmethod
    def validate_model_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El nombre del modelo LLM no puede estar vacío")
        return cleaned

    @field_validator("ai_supported_languages")
    @classmethod
    def validate_supported_languages(cls, value: str) -> str:
        codes = _parse_language_codes(value)
        if not codes:
            raise ValueError("Debe configurarse al menos un idioma soportado")
        for code in codes:
            if not _LANG_CODE_RE.match(code):
                raise ValueError(f"Código de idioma inválido en AI_SUPPORTED_LANGUAGES: {code!r}")
        return ",".join(codes)

    @property
    def supported_languages(self) -> tuple[str, ...]:
        return _parse_language_codes(self.ai_supported_languages)

    @property
    def graphql_url(self) -> str:
        return f"{self.repository_url}/internal/graphql"

    @property
    def repository_health_url(self) -> str:
        return f"{self.repository_url}/health"

    @property
    def gemini_api_key_value(self) -> str:
        return self.gemini_api_key.get_secret_value().strip()


def _parse_language_codes(raw: str) -> tuple[str, ...]:
    seen: list[str] = []
    for part in raw.split(","):
        cleaned = part.strip().lower()
        if cleaned and cleaned not in seen:
            seen.append(cleaned)
    return tuple(seen)


@lru_cache
def get_settings() -> Settings:
    return Settings()
