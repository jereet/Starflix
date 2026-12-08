from typing import Any, Protocol


class LLMUnavailableError(Exception):
    """El proveedor no responde o el modelo no está disponible (dispara `degraded`)."""


class LLMResponseError(Exception):
    """El proveedor respondió, pero sin un JSON válido para el esquema pedido."""


class LLMProvider(Protocol):
    """Puerto de inferencia. Hoy solo existe `OllamaProvider` (D6)."""

    @property
    def model(self) -> str: ...

    def prefetch(self) -> None:
        """Inicia en segundo plano la preparación del modelo (por ejemplo, su descarga)."""

    async def ensure_ready(self, timeout_s: float) -> None:
        """Espera a que el modelo esté listo o lanza `LLMUnavailableError`."""

    async def generate_json(
        self, system: str, user: str, schema: dict[str, Any]
    ) -> dict[str, Any]:
        """Devuelve la respuesta del modelo como objeto JSON que respeta `schema`."""

    async def close(self) -> None: ...
