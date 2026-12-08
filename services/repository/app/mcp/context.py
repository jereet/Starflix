from dataclasses import dataclass

from app.config import Settings
from app.db import DatabaseManager


@dataclass(frozen=True)
class MCPContext:
    """Dependencias compartidas inyectadas en las herramientas de Repository MCP."""

    db: DatabaseManager
    settings: Settings


def clamp_batch_limit(limit: int, settings: Settings, default: int | None = None) -> int:
    effective_default = default if default is not None else settings.mcp_default_batch_size
    if limit < 1:
        return effective_default
    return min(limit, settings.mcp_max_batch_size)


def ensure_batch_limit(count: int, settings: Settings, label: str = "lote") -> None:
    if count > settings.mcp_max_batch_size:
        raise ValueError(
            f"El {label} excede el máximo permitido de {settings.mcp_max_batch_size} elementos por llamada MCP."
        )
