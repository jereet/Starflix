from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración de recommendation-service cargada y validada desde variables de entorno."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    host: str = "0.0.0.0"
    port: int = Field(default=3002, ge=1, le=65535)
    log_level: Literal["debug", "info", "warn", "warning", "error"] = "info"

    data_dir: Path = Path("/data")

    repository_mode: Literal["graphql", "mock"] = "graphql"
    repository_url: str = "http://repository:8000"
    repository_timeout_ms: int = Field(default=15000, ge=500, le=120000)
    repository_movies_batch_size: int = Field(default=2000, ge=1, le=5000)
    repository_reviews_batch_size: int = Field(default=4000, ge=1, le=5000)

    rabbitmq_mode: Literal["amqp", "mock"] = "amqp"
    rabbitmq_url: str = "amqp://starflix:starflix@rabbitmq:5672/"
    rabbitmq_exchange: str = "starflix.events"
    rabbitmq_reconnect_ms: int = Field(default=3000, ge=100, le=60000)

    default_recommendations_limit: int = Field(default=12, ge=1, le=50)
    default_similar_limit: int = Field(default=10, ge=1, le=50)
    max_limit: int = Field(default=50, ge=1, le=100)

    precomputed_user_top_k: int = Field(default=24, ge=1, le=100)
    precomputed_similar_top_k: int = Field(default=20, ge=1, le=100)
    min_user_reviews_for_personalized: int = Field(default=3, ge=1, le=50)

    tfidf_max_features: int = Field(default=25000, ge=500, le=100000)
    lsa_components: int = Field(default=128, ge=8, le=512)
    svd_components: int = Field(default=48, ge=4, le=256)

    mmr_lambda: float = Field(default=0.85, ge=0.0, le=1.0)
    max_per_director: int = Field(default=2, ge=1, le=20)
    max_per_franchise: int = Field(default=2, ge=1, le=20)

    @field_validator("repository_url")
    @classmethod
    def validate_repository_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("http://") or cleaned.startswith("https://")):
            raise ValueError("REPOSITORY_URL debe comenzar con http:// o https://")
        return cleaned

    @field_validator("rabbitmq_exchange")
    @classmethod
    def validate_exchange(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("RABBITMQ_EXCHANGE no puede ser vacío")
        return cleaned


@lru_cache
def get_settings() -> Settings:
    return Settings()
