import asyncio
import logging
import time

from app.clients.messaging import CatalogCleanedEvent, MessagingBus
from app.clients.repository import RepositoryClient
from app.config import Settings
from app.engine.builder import build_recommendation_index
from app.engine.index import CatalogMovieInput, RecommendationIndex, ReviewInput
from app.engine.storage import load_index_if_valid, save_index_atomic
from app.errors import recommendations_locked
from app.schemas import (
    HealthResponse,
    IndexLifecycleStatus,
    RecommendationsResponse,
    SimilarMoviesResponse,
)

logger = logging.getLogger(__name__)


class RecommendationCoordinator:
    """
    Orquesta el ciclo de vida del motor de recomendaciones:
    - Warm start: carga artefactos previos de `recommendation_data` (< 1 s) sin publicar eventos.
    - Cold start: responde `423 RECOMMENDATIONS_INDEXING` mientras espera `catalog.cleaned`
      (o auto-inicia si `repository.systemState` ya reporta `curation.status == "done"`).
    - `recommendations.ready` se publica solo al construir y activar un índice nuevo.
    """

    def __init__(
        self,
        settings: Settings,
        repository: RepositoryClient,
        messaging: MessagingBus,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._messaging = messaging
        self._index: RecommendationIndex | None = None
        self._status: IndexLifecycleStatus = "pending"
        self._build_lock = asyncio.Lock()
        self._recovery_task: asyncio.Task[None] | None = None

    @property
    def index_status(self) -> IndexLifecycleStatus:
        return self._status

    @property
    def current_index(self) -> RecommendationIndex | None:
        return self._index

    async def start(self) -> None:
        loaded = await asyncio.to_thread(load_index_if_valid, self._settings.data_dir)
        if loaded is not None:
            self._index = loaded
            self._status = "ready"
            logger.info(
                "Índice de recomendaciones cargado desde disco (warm start)",
                extra={
                    "version": loaded.version,
                    "data_version": loaded.data_version,
                    "movies": loaded.movie_count,
                    "users": loaded.user_count,
                },
            )

        await self._messaging.start(self.handle_catalog_cleaned)

        if self._index is None:
            self._recovery_task = asyncio.create_task(
                self._check_auto_recovery(), name="recommendation-auto-recovery"
            )

    async def stop(self) -> None:
        if self._recovery_task is not None:
            self._recovery_task.cancel()
            try:
                await self._recovery_task
            except asyncio.CancelledError:
                pass
            self._recovery_task = None

        await self._messaging.stop()
        await self._repository.close()

    async def _check_auto_recovery(self) -> None:
        """
        Si el contenedor arranca sin artefactos en disco pero la curación en Repository
        ya finalizó (`status == "done"`), dispara la indexación sin quedar bloqueado.
        """
        for delay in (0.0, 2.0, 5.0):
            if self._index is not None:
                return
            if delay > 0:
                await asyncio.sleep(delay)
            try:
                snap = await self._repository.fetch_system_state()
            except Exception as exc:
                logger.warning("No se pudo consultar systemState en auto-recovery: %s", exc)
                continue

            if snap.curation_status == "done":
                logger.info(
                    "Auto-recuperación activada: Repository reporta curación completada",
                    extra={"data_version": snap.data_version},
                )
                try:
                    await self.build_and_activate(data_version=snap.data_version or "v1")
                except Exception as exc:
                    logger.error("Error durante indexación por auto-recovery: %s", exc)
                return

            if snap.curation_status in {"pending", "running", "degraded"}:
                return

    async def handle_catalog_cleaned(self, event: CatalogCleanedEvent) -> None:
        if event.status.lower() == "degraded":
            logger.warning(
                "Evento catalog.cleaned recibido en estado degraded; se mantiene recomendador bloqueado."
            )
            return

        await self.build_and_activate(data_version=event.data_version or "v1")

    async def build_and_activate(self, data_version: str = "v1") -> RecommendationIndex:
        async with self._build_lock:
            if self._index is not None and self._index.data_version == data_version:
                logger.info(
                    "Índice ya activo para este data_version; no se reconstruye ni se republica",
                    extra={"version": self._index.version, "data_version": data_version},
                )
                return self._index

            if self._index is None:
                self._status = "indexing"

            t0 = time.perf_counter()
            try:
                movies = await self._repository.fetch_all_movies()
                reviews = await self._repository.fetch_all_reviews()
                new_index = await asyncio.to_thread(
                    self._build_and_persist_sync,
                    movies,
                    reviews,
                    data_version,
                )
            except Exception:
                if self._index is None:
                    self._status = "pending"
                raise

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            self._index = new_index
            self._status = "ready"

            logger.info(
                "Índice de recomendaciones construido y persistido",
                extra={
                    "version": new_index.version,
                    "data_version": new_index.data_version,
                    "movies": new_index.movie_count,
                    "users": new_index.user_count,
                    "elapsed_ms": elapsed_ms,
                },
            )
            await self._messaging.publish_recommendations_ready(
                new_index.version, new_index.data_version
            )
            return new_index

    def _build_and_persist_sync(
        self,
        movies: list[CatalogMovieInput],
        reviews: list[ReviewInput],
        data_version: str,
    ) -> RecommendationIndex:
        built = build_recommendation_index(
            movies,
            reviews,
            self._settings,
            data_version=data_version,
        )
        save_index_atomic(built, self._settings.data_dir)
        return built

    def require_ready_index(self) -> RecommendationIndex:
        idx = self._index
        if idx is None:
            raise recommendations_locked()
        return idx

    def recommend(self, user_id: str | None, limit: int) -> RecommendationsResponse:
        idx = self.require_ready_index()
        return idx.recommend_for_user(user_id=user_id, limit=limit)

    def similar(self, movie_id: str, limit: int) -> SimilarMoviesResponse:
        idx = self.require_ready_index()
        return idx.similar_for_movie(movie_id=movie_id, limit=limit)

    def health_snapshot(self) -> HealthResponse:
        idx = self._index
        return HealthResponse(
            indexStatus=self._status,
            version=idx.version if idx else None,
            dataVersion=idx.data_version if idx else None,
            indexedAt=idx.indexed_at if idx else None,
            rabbitmq=self._messaging.status(),
        )
