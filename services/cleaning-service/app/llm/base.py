from typing import Any, Protocol


class LLMUnavailableError(Exception):
    """El proveedor no responde, rechaza la clave o sigue saturado tras los reintentos (→ `degraded`)."""


class LLMResponseError(Exception):
    """El proveedor respondió, pero sin un JSON interpretable."""


class LLMProvider(Protocol):
    """Puerto de inferencia. La implementación vigente es `GeminiProvider` (D13)."""

    @property
    def model(self) -> str: ...

    async def ensure_ready(self, timeout_s: float) -> None:
        """Verifica que el proveedor y el modelo estén disponibles o lanza `LLMUnavailableError`."""

    async def generate_json(self, prompt: str) -> Any:
        """Devuelve la respuesta del modelo ya parseada como JSON."""

    async def close(self) -> None: ...
