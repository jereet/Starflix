from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de cleaning-service cargada y validada desde variables de entorno."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    host: str = "0.0.0.0"
    port: int = Field(default=3004, ge=1, le=65535)
    log_level: Literal["debug", "info", "warn", "warning", "error"] = "info"

    repository_url: str = "http://repository:8000"
    repository_timeout_ms: int = Field(default=60000, ge=500, le=600000)
    repository_read_batch_size: int = Field(default=5000, ge=1, le=5000)
    repository_write_batch_size: int = Field(default=1000, ge=1, le=5000)
    mcp_batch_size: int = Field(default=100, ge=1, le=100)

    rabbitmq_url: str = "amqp://starflix:starflix@rabbitmq:5672/"
    rabbitmq_exchange: str = "starflix.events"
    rabbitmq_reconnect_ms: int = Field(default=3000, ge=100, le=60000)
    rabbitmq_publish_timeout_ms: int = Field(default=10000, ge=500, le=120000)

    gemini_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_api_key: str = ""
    llm_model: str = "gemma-4-26b-a4b-it"
    llm_request_timeout_ms: int = Field(default=180000, ge=1000, le=900000)
    llm_ready_timeout_s: int = Field(default=30, ge=0, le=600)
    llm_batch_size: int = Field(default=25, ge=1, le=100)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_concurrency: int = Field(default=2, ge=1, le=16)
    llm_max_attempts: int = Field(default=10, ge=1, le=30)
    llm_backoff_cap_s: float = Field(default=30.0, ge=0.0, le=300.0)
    degraded_retry_interval_s: int = Field(default=45, ge=5, le=3600)

    @field_validator("repository_url", "gemini_url")
    @classmethod
    def validate_http_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("La URL debe comenzar con http:// o https://")
        return cleaned

    @field_validator("rabbitmq_exchange", "llm_model")
    @classmethod
    def validate_not_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("El valor no puede ser vacío")
        return cleaned

    @property
    def graphql_url(self) -> str:
        return f"{self.repository_url}/internal/graphql"

    @property
    def mcp_url(self) -> str:
        return f"{self.repository_url}/internal/mcp"


@lru_cache
def get_settings() -> Settings:
    return Settings()
