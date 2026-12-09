"""Dobles de prueba en memoria. El servicio en runtime usa siempre los clientes reales."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from app.clients.repository_cache import (
    CachedTranslation,
    RepositoryCacheError,
    TranslationCacheWrite,
)
from app.errors import LLMUnavailableError
from app.llm.base import TranslationOptions


class MockTranslationCacheClient:
    """Doble en memoria de `TranslationCacheClient` (solo tests, inyectable en `create_app`)."""

    def __init__(
        self,
        *,
        initial_entries: Sequence[CachedTranslation] = (),
        healthy: bool = True,
        fail_on_read: bool = False,
        fail_on_write: bool = False,
    ) -> None:
        self._store: dict[str, CachedTranslation] = {entry.id: entry for entry in initial_entries}
        self.healthy = healthy
        self.fail_on_read = fail_on_read
        self.fail_on_write = fail_on_write
        self.get_calls: int = 0
        self.save_calls: int = 0

    async def check_health(self) -> bool:
        return self.healthy

    async def get_translations(self, ids: Sequence[str]) -> dict[str, CachedTranslation]:
        self.get_calls += 1
        if self.fail_on_read:
            raise RepositoryCacheError(
                "Falla simulada al leer caché en repository.",
                graphql_code="DATABASE_UNAVAILABLE",
            )
        return {item_id: self._store[item_id] for item_id in ids if item_id in self._store}

    async def save_translations(self, entries: Sequence[TranslationCacheWrite]) -> int:
        self.save_calls += 1
        if self.fail_on_write:
            raise RepositoryCacheError(
                "Falla simulada al guardar caché en repository.",
                graphql_code="DATABASE_UNAVAILABLE",
            )
        now = datetime.now(tz=UTC).isoformat()
        written = 0
        for entry in entries:
            entry_id = entry.id.strip()
            if not entry_id:
                continue
            self._store[entry_id] = CachedTranslation(
                id=entry_id,
                source_hash=entry.source_hash,
                language=entry.language,
                translated=entry.translated,
                model=entry.model,
                created_at=now,
            )
            written += 1
        return written

    async def close(self) -> None:
        return None


class MockTranslationProvider:
    """Doble determinístico de `TranslationProvider` (solo tests): no realiza llamadas externas."""

    def __init__(
        self,
        *,
        model: str = "mock-translator",
        configured: bool = True,
        fail_with_unavailable: bool = False,
        translator: Callable[[str, str, TranslationOptions], str] | None = None,
    ) -> None:
        self._model = model
        self._configured = configured
        self.fail_with_unavailable = fail_with_unavailable
        self._translator = translator
        self.calls: int = 0
        self.received_batches: list[list[str]] = []

    @property
    def model(self) -> str:
        return self._model

    @property
    def is_configured(self) -> bool:
        return self._configured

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
            raise LLMUnavailableError()

        if self._translator is not None:
            return [self._translator(text, target_language, options) for text in batch]

        if options.source_language and options.source_language == target_language:
            return batch

        return [f"[{target_language}] {text}" for text in batch]

    async def close(self) -> None:
        return None
