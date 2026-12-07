from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración del microservicio Repository cargada desde variables de entorno."""

    model_config = SettingsConfigDict(env_prefix="", extra="ignore")

    mongo_uri: str = "mongodb://mongodb:27017"
    mongo_db: str = "peliculas-proyectos"
    host: str = "0.0.0.0"
    port: int = 8000
    server_selection_timeout_ms: int = 3000
    max_page_limit: int = 100
    max_cursor_limit: int = 5000
    max_bulk_size: int = 5000
    graphql_ide_enabled: bool = False
    mcp_default_batch_size: int = 25
    mcp_max_batch_size: int = 100
    mcp_allowed_hosts: list[str] = [
        "repository:*",
        "localhost:*",
        "127.0.0.1:*",
        "test:*",
        "test",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
