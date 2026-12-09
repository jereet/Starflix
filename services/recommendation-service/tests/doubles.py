"""Dobles de prueba en memoria. El servicio en runtime usa siempre los clientes reales."""

from app.clients.messaging import (
    CatalogCleanedHandler,
    build_recommendations_ready_envelope,
    parse_catalog_cleaned_envelope,
)
from app.clients.repository import SystemStateSnapshot
from app.engine.index import CatalogMovieInput, ReviewInput
from app.schemas import RabbitMQConnectionStatus


class MockRepositoryClient:
    """Doble de prueba en memoria de `RepositoryClient` (solo tests, inyectable en `create_app`)."""

    def __init__(
        self,
        movies: list[CatalogMovieInput] | None = None,
        reviews: list[ReviewInput] | None = None,
        curation_status: str = "pending",
        data_version: str | None = "v1",
    ) -> None:
        self.movies = list(movies or [])
        self.reviews = list(reviews or [])
        self.curation_status = curation_status
        self.data_version = data_version
        self.fetch_movies_calls = 0
        self.fetch_reviews_calls = 0

    async def fetch_system_state(self) -> SystemStateSnapshot:
        return SystemStateSnapshot(
            curation_status=self.curation_status,
            data_version=self.data_version,
        )

    async def fetch_all_movies(self) -> list[CatalogMovieInput]:
        self.fetch_movies_calls += 1
        return list(self.movies)

    async def fetch_all_reviews(self) -> list[ReviewInput]:
        self.fetch_reviews_calls += 1
        return list(self.reviews)

    async def close(self) -> None:
        return None


class MockMessagingBus:
    """Doble de prueba en memoria de `MessagingBus` (solo tests, inyectable en `create_app`)."""

    def __init__(self) -> None:
        self._handler: CatalogCleanedHandler | None = None
        self.published_ready: list[tuple[str, bytes]] = []
        self._seen_ids: set[str] = set()

    def status(self) -> RabbitMQConnectionStatus:
        return "connected"

    async def start(self, on_catalog_cleaned: CatalogCleanedHandler) -> None:
        self._handler = on_catalog_cleaned

    async def stop(self) -> None:
        self._handler = None

    async def publish_recommendations_ready(
        self, version: str, data_version: str
    ) -> None:
        msg_id, raw = build_recommendations_ready_envelope(version, data_version)
        self.published_ready.append((msg_id, raw))

    async def emit_raw_catalog_cleaned(
        self, raw_body: bytes, message_id: str | None = None
    ) -> bool:
        if message_id and message_id in self._seen_ids:
            return False
        event = parse_catalog_cleaned_envelope(raw_body)
        if self._handler is not None:
            await self._handler(event)
        if message_id:
            self._seen_ids.add(message_id)
        return True
