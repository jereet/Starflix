"""Puerto desacoplado de proveedores de traducción LLM y tipos compartidos."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

ContentType = Literal["synopsis", "review", "generic"]


@dataclass(frozen=True, slots=True)
class TranslationOptions:
    """Metadatos de contexto para mejorar la calidad y fidelidad de la traducción."""

    content_type: ContentType = "generic"
    movie_title: str | None = None
    preserve_title: bool = True
    source_language: str | None = None


class LLMResponseError(Exception):
    """Error interno cuando el modelo devuelve una salida malformada o desalineada."""


class TranslationProvider(Protocol):
    """Puerto desacoplado que implementa cada proveedor LLM de traducción."""

    @property
    def model(self) -> str: ...

    @property
    def is_configured(self) -> bool: ...

    async def translate_batch(
        self,
        texts: Sequence[str],
        target_language: str,
        options: TranslationOptions,
    ) -> list[str]: ...

    async def close(self) -> None: ...
