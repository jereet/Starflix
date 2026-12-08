"""Puerto y adaptadores de caché de traducciones persistida en repository."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx

from app.config import Settings

_GET_TRANSLATIONS_QUERY = """
query GetCachedTranslations($ids: [ID!]!) {
  translations(ids: $ids) {
    id
    sourceHash
    language
    translated
    model
    createdAt
  }
}
"""

_SAVE_TRANSLATIONS_MUTATION = """
mutation SaveCachedTranslations($entries: [TranslationInput!]!) {
  saveTranslations(entries: $entries) {
    matchedCount
    modifiedCount
    upsertedCount
    deletedCount
  }
}
"""


@dataclass(frozen=True, slots=True)
class CachedTranslation:
    """Registro de traducción recuperado de la colección translations vía repository."""

    id: str
    source_hash: str
    language: str
    translated: str
    model: str
    created_at: str


@dataclass(frozen=True, slots=True)
class TranslationCacheWrite:
    """Entrada a persistir en la colección translations vía saveTranslations."""

    id: str
    source_hash: str
    language: str
    translated: str
    model: str


class RepositoryCacheError(Exception):
    """Error controlado al comunicarse con el endpoint GraphQL de repository."""

    def __init__(self, message: str, *, graphql_code: str | None = None) -> None:
        super().__init__(message)
        self.graphql_code = graphql_code


class TranslationCacheClient(Protocol):
    """Puerto desacoplado de acceso a la caché de traducciones en repository."""

    async def check_health(self) -> bool: ...

    async def get_translations(self, ids: Sequence[str]) -> dict[str, CachedTranslation]: ...

    async def save_translations(self, entries: Sequence[TranslationCacheWrite]) -> int: ...

    async def close(self) -> None: ...


class GraphqlTranslationCacheClient:
    """Cliente HTTP GraphQL contra POST /internal/graphql y GET /health de repository."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._timeout_s = settings.repository_timeout_ms / 1000.0
        self._client = httpx.AsyncClient(
            base_url=settings.repository_url,
            timeout=self._timeout_s,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def check_health(self) -> bool:
        try:
            response = await self._client.get("/health", timeout=min(self._timeout_s, 5.0))
            return response.status_code == 200
        except httpx.HTTPError:
            return False

    async def get_translations(self, ids: Sequence[str]) -> dict[str, CachedTranslation]:
        unique_ids = list(dict.fromkeys(item_id.strip() for item_id in ids if item_id.strip()))
        if not unique_ids:
            return {}

        data = await self._execute_graphql(
            query=_GET_TRANSLATIONS_QUERY,
            variables={"ids": unique_ids},
        )
        rows = data.get("translations")
        if not isinstance(rows, list):
            raise RepositoryCacheError("Respuesta GraphQL inválida: falta el listado translations.")

        result: dict[str, CachedTranslation] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise RepositoryCacheError("Elemento inválido en respuesta translations.")
            entry_id = str(row.get("id", "")).strip()
            if not entry_id:
                continue
            result[entry_id] = CachedTranslation(
                id=entry_id,
                source_hash=str(row.get("sourceHash", "")),
                language=str(row.get("language", "")),
                translated=str(row.get("translated", "")),
                model=str(row.get("model", "")),
                created_at=str(row.get("createdAt", "")),
            )
        return result

    async def save_translations(self, entries: Sequence[TranslationCacheWrite]) -> int:
        if not entries:
            return 0

        deduped: dict[str, TranslationCacheWrite] = {}
        for entry in entries:
            entry_id = entry.id.strip()
            if entry_id:
                deduped[entry_id] = entry
        if not deduped:
            return 0

        payload_entries = [
            {
                "id": item.id,
                "sourceHash": item.source_hash,
                "language": item.language,
                "translated": item.translated,
                "model": item.model,
            }
            for item in deduped.values()
        ]
        data = await self._execute_graphql(
            query=_SAVE_TRANSLATIONS_MUTATION,
            variables={"entries": payload_entries},
        )
        summary = data.get("saveTranslations")
        if not isinstance(summary, dict):
            raise RepositoryCacheError(
                "Respuesta GraphQL inválida: falta el resultado de saveTranslations."
            )
        upserted = int(summary.get("upsertedCount", 0))
        modified = int(summary.get("modifiedCount", 0))
        return upserted + modified

    async def _execute_graphql(
        self,
        *,
        query: str,
        variables: dict[str, Any],
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(
                "/internal/graphql",
                json={"query": query, "variables": variables},
            )
        except httpx.TimeoutException as exc:
            raise RepositoryCacheError("Tiempo de espera agotado al consultar repository.") from exc
        except httpx.HTTPError as exc:
            raise RepositoryCacheError("Error de red al comunicarse con repository.") from exc

        if response.status_code != 200:
            raise RepositoryCacheError(
                f"Repository respondió con estado HTTP inesperado ({response.status_code})."
            )

        try:
            body = response.json()
        except ValueError as exc:
            raise RepositoryCacheError("Repository devolvió una respuesta JSON inválida.") from exc

        if not isinstance(body, dict):
            raise RepositoryCacheError("Respuesta GraphQL inesperada desde repository.")

        errors = body.get("errors")
        if isinstance(errors, list) and errors:
            first_error = errors[0] if isinstance(errors[0], dict) else {}
            extensions = first_error.get("extensions")
            code = (
                str(extensions.get("code"))
                if isinstance(extensions, dict) and extensions.get("code")
                else None
            )
            raise RepositoryCacheError(
                "Repository rechazó la operación GraphQL.",
                graphql_code=code,
            )

        data = body.get("data")
        if not isinstance(data, dict):
            raise RepositoryCacheError("Respuesta GraphQL sin campo data válido.")
        return data


class MockTranslationCacheClient:
    """Implementación en memoria de TranslationCacheClient para modo mock y pruebas unitarias."""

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


def build_cache_client(settings: Settings) -> TranslationCacheClient:
    """Construye el cliente de caché acorde a REPOSITORY_MODE."""
    if settings.repository_mode == "mock":
        return MockTranslationCacheClient()
    return GraphqlTranslationCacheClient(settings)
