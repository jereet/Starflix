"""Adaptador mock determinístico de TranslationProvider para pruebas y ejecución offline."""

from collections.abc import Callable, Sequence

from app.errors import LLMUnavailableError
from app.llm.base import TranslationOptions


class MockTranslationProvider:
    """Proveedor determinístico en memoria que no realiza llamadas externas."""

    def __init__(
        self,
        *,
        model: str = "mock-translator",
        fail_with_unavailable: bool = False,
        translator: Callable[[str, str, TranslationOptions], str] | None = None,
    ) -> None:
        self._model = model
        self.fail_with_unavailable = fail_with_unavailable
        self._translator = translator
        self.calls: int = 0
        self.received_batches: list[list[str]] = []

    @property
    def model(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return True

    async def translate_batch(
        self,
        texts: Sequence[str],
        target_language: str,
        options: TranslationOptions,
    ) -> list[str]:
        if not texts:
            return []

        self.calls += 1
        batch = list(texts)
        self.received_batches.append(batch)

        if self.fail_with_unavailable:
            raise LLMUnavailableError(
                "El proveedor de traducción mock está simulando indisponibilidad."
            )

        if self._translator is not None:
            return [self._translator(text, target_language, options) for text in batch]

        if options.source_language and options.source_language == target_language:
            return batch

        return [f"[{target_language}] {text}" for text in batch]

    async def close(self) -> None:
        return None
