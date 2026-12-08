"""Coordinador del ciclo de vida de la curación.

Corre en segundo plano sin bloquear la API HTTP:
- **Arranque en caliente** (`system_state.curation.status == "done"`): reasegura los
  índices post-curación (idempotente) y queda listo, sin reprocesar ni republicar.
- **Arranque en frío o recuperación** (`pending`, `running` interrumpido o `degraded`):
  ejecuta las fases idempotentes 1 a 6 y publica `catalog.cleaned` al llegar a `done`.
- **Modo degradado:** si el LLM no está disponible, persiste `degraded` sin publicar y
  reintenta cada `DEGRADED_RETRY_INTERVAL_S`.
"""

import asyncio
import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from app.clients.rabbitmq import EventPublisher, build_catalog_cleaned_envelope
from app.clients.repository_graphql import (
    CurationState,
    RepositoryError,
    RepositoryGraphQLClient,
    RepositoryUnavailableError,
)
from app.clients.repository_mcp import McpSession
from app.config import Settings
from app.llm.base import LLMProvider, LLMUnavailableError
from app.pipeline.movies_stage import MoviesStage
from app.pipeline.reviews_stage import ReviewsStage
from app.pipeline.semantic_movies import SemanticMoviesStage
from app.pipeline.semantic_reviews import SemanticReviewsStage

logger = logging.getLogger(__name__)

_STATE_POLL_S = 3.0


class McpConnector(Protocol):
    def connect(self) -> AbstractAsyncContextManager[McpSession]: ...


class IntegrityConflictError(Exception):
    """El índice único `(user_id, movie_id)` no se pudo crear tras reconsolidar votos."""


@dataclass
class Snapshot:
    status: str = "pending"
    run_id: str | None = None
    data_version: str | None = None
    phase: str | None = None
    detail: str | None = None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id() -> str:
    return "run_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


class CurationCoordinator:
    def __init__(
        self,
        settings: Settings,
        repository: RepositoryGraphQLClient,
        mcp: McpConnector,
        llm: LLMProvider,
        publisher: EventPublisher,
    ) -> None:
        self._settings = settings
        self._repo = repository
        self._mcp = mcp
        self._llm = llm
        self._publisher = publisher
        self._movies = MoviesStage(repository, settings)
        self._reviews = ReviewsStage(repository, settings)
        self._semantic_movies = SemanticMoviesStage(llm, settings)
        self._semantic_reviews = SemanticReviewsStage(llm, settings)
        self._task: asyncio.Task[None] | None = None
        self.snapshot = Snapshot()

    # --- ciclo de vida del proceso ---

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run(), name="curation-coordinator")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def run(self) -> None:
        """Bucle principal: reintenta hasta alcanzar `done` (o detecta arranque en caliente)."""
        while True:
            state = await self._read_state()
            if state.status == "done":
                await self._warm_start(state)
                return
            if state.status == "degraded" and not await self._llm_available():
                await asyncio.sleep(self._settings.degraded_retry_interval_s)
                continue
            try:
                await self._curate(state)
                return
            except asyncio.CancelledError:
                raise
            except LLMUnavailableError as exc:
                await self._mark_degraded(f"LLM no disponible: {exc}")
            except IntegrityConflictError as exc:
                await self._mark_degraded(str(exc))
            except Exception as exc:  # repository o MCP caídos a mitad de la corrida
                logger.exception("La curación se interrumpió: %s", exc)
                self.snapshot.detail = f"Curación interrumpida: {exc}"
            await asyncio.sleep(self._settings.degraded_retry_interval_s)

    async def _llm_available(self) -> bool:
        """En `degraded`, solo se reintenta la curación cuando el modelo ya responde."""
        self.snapshot.status = "degraded"
        try:
            await self._llm.ensure_ready(0)
            return True
        except LLMUnavailableError as exc:
            logger.info("El LLM sigue sin estar disponible (%s); se reintentará", exc)
            return False

    async def _read_state(self) -> CurationState:
        while True:
            try:
                return await self._repo.get_system_state()
            except RepositoryError as exc:
                logger.warning("repository todavía no responde (%s); reintentando", exc.message)
                await asyncio.sleep(_STATE_POLL_S)

    async def _warm_start(self, state: CurationState) -> None:
        run_id = (state.metrics or {}).get("runId") or state.data_version
        self.snapshot = Snapshot("done", run_id, state.data_version, None, "Arranque en caliente")
        logger.info("Arranque en caliente: el catálogo ya está curado (dataVersion=%s)", state.data_version)
        try:
            await self._repo.ensure_post_curation_indexes()
        except RepositoryError as exc:
            logger.warning("No se pudieron reasegurar los índices post-curación: %s", exc.message)

    # --- curación completa ---

    async def _curate(self, state: CurationState) -> None:
        previous_metrics = state.metrics or {}
        resumable = state.status in {"running", "degraded"} and previous_metrics.get("runId")
        run_id = str(previous_metrics["runId"]) if resumable else new_run_id()
        started_at = state.started_at if resumable and state.started_at else utc_now_iso()
        metrics: dict[str, Any] = {"runId": run_id}
        self.snapshot = Snapshot("running", run_id, None, "inicio")

        await self._persist("running", started_at, metrics)
        logger.info("Curación %s (%s)", "reanudada" if resumable else "iniciada", run_id)
        self._llm.prefetch()

        async with self._mcp.connect() as session:
            metrics["snapshotBefore"] = await self._safe_snapshot(session)

            await self._phase("fase 1: normalización de películas", started_at, metrics)
            normalized = await self._movies.normalize(run_id)
            metrics["movies"] = {
                "scanned": normalized.scanned,
                "patched": normalized.patched,
                "fixesByType": dict(normalized.fixes_by_type),
                "deferredToLlm": len(normalized.deferred),
            }

            await self._phase("fase 2: deduplicación de películas", started_at, metrics)
            dedup = await self._movies.deduplicate(run_id)
            metrics["duplicates"] = {"groups": dedup.groups, "quarantined": dedup.quarantined}

            await self._phase("fase 3: saneamiento de reseñas", started_at, metrics)
            sanitized = await self._reviews.sanitize(run_id)
            metrics["reviews"] = {
                "scanned": sanitized.scanned,
                "removed": sanitized.removed,
                "patched": sanitized.patched,
                "byType": dict(sanitized.by_type),
            }

            await self._phase("fase 4: votos duplicados", started_at, metrics)
            votes = await self._reviews.consolidate_votes(run_id)
            metrics["duplicateVotes"] = {"groups": votes.groups, "removed": votes.removed}

            await self._phase("esperando el modelo LLM", started_at, metrics)
            await self._llm.ensure_ready(self._settings.llm_ready_timeout_s)

            await self._phase("fase 5a: películas con LLM", started_at, metrics)
            semantic_movies = await self._semantic_movies.run(session, run_id)
            metrics["llmMovies"] = {
                "tasks": semantic_movies.tasks,
                "resolved": semantic_movies.resolved_by_llm,
                "nulled": semantic_movies.fallback_null,
                "rejected": len(semantic_movies.rejected),
            }

            await self._phase("fase 5b: reseñas con LLM", started_at, metrics)
            semantic_reviews = await self._semantic_reviews.run(session, run_id)
            metrics["llmReviews"] = {
                "reviews": semantic_reviews.reviews,
                "inferred": semantic_reviews.inferred,
                "removed": semantic_reviews.removed,
                "llmCalls": semantic_reviews.llm_calls,
                "cacheHits": semantic_reviews.cache_hits,
                "rejected": semantic_reviews.rejected,
            }

            await self._phase("fase 6: índices y cierre", started_at, metrics)
            await self._ensure_indexes(run_id)
            metrics["materializedUsers"] = await self._repo.materialize_users()
            metrics["snapshotAfter"] = await self._safe_snapshot(session)

        await self._finish(run_id, started_at, metrics)

    async def _ensure_indexes(self, run_id: str) -> None:
        try:
            await self._repo.ensure_post_curation_indexes()
            return
        except RepositoryError as exc:
            if exc.code != "CONFLICT":
                raise
            logger.warning("Quedaron votos duplicados; se reejecuta la fase 4 una vez")
        await self._reviews.consolidate_votes(run_id)
        try:
            await self._repo.ensure_post_curation_indexes()
        except RepositoryError as exc:
            if exc.code == "CONFLICT":
                raise IntegrityConflictError(
                    "No se pudo crear el índice único (user_id, movie_id): persisten votos duplicados."
                ) from exc
            raise

    async def _finish(self, run_id: str, started_at: str, metrics: dict[str, Any]) -> None:
        finished_at = utc_now_iso()
        metrics.pop("phase", None)
        await self._repo.update_curation_state(
            status="done",
            startedAt=started_at,
            finishedAt=finished_at,
            metrics=metrics,
            dataVersion=run_id,
        )
        self.snapshot = Snapshot("done", run_id, run_id, None, "Curación finalizada")
        logger.info("Curación %s finalizada; publicando catalog.cleaned", run_id)
        message_id, body = build_catalog_cleaned_envelope(
            data_version=run_id,
            run_id=run_id,
            started_at=started_at,
            finished_at=finished_at,
            metrics=_event_metrics(metrics),
        )
        await self._publisher.publish_catalog_cleaned(message_id, body)

    # --- utilidades ---

    async def _phase(self, name: str, started_at: str, metrics: dict[str, Any]) -> None:
        self.snapshot.phase = name
        metrics["phase"] = name
        logger.info("Curación %s: %s", self.snapshot.run_id, name)
        await self._persist("running", started_at, metrics)

    async def _persist(self, status: str, started_at: str, metrics: dict[str, Any]) -> None:
        await self._repo.update_curation_state(status=status, startedAt=started_at, metrics=metrics)

    async def _mark_degraded(self, reason: str) -> None:
        logger.error("Curación degradada: %s", reason)
        self.snapshot.status = "degraded"
        self.snapshot.detail = reason
        try:
            state = await self._repo.get_system_state()
            metrics = dict(state.metrics or {})
            metrics["degradedReason"] = reason
            await self._repo.update_curation_state(status="degraded", metrics=metrics)
        except RepositoryUnavailableError as exc:
            logger.warning("No se pudo persistir el estado degraded: %s", exc.message)

    async def _safe_snapshot(self, session: McpSession) -> dict[str, Any] | None:
        try:
            return await session.get_curation_snapshot()
        except Exception as exc:
            logger.warning("No se pudo obtener get_curation_snapshot: %s", exc)
            return None


def _event_metrics(metrics: dict[str, Any]) -> dict[str, Any]:
    """Resumen compacto para el evento (sin los snapshots de diagnóstico)."""
    return {k: v for k, v in metrics.items() if not k.startswith("snapshot") and k != "runId"}

