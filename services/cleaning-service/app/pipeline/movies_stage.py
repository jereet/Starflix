"""Fases determinísticas de `movies`: normalización (fase 1) y deduplicación (fase 2)."""

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from app.clients.repository_graphql import RepositoryGraphQLClient
from app.config import Settings
from app.pipeline.audit import audit_entry, write_in_chunks
from app.pipeline.movies_rules import (
    MovieEvaluation,
    duplicate_key,
    evaluate_movie,
    movie_id_of,
    pick_canonical,
)

logger = logging.getLogger(__name__)


@dataclass
class NormalizationResult:
    scanned: int = 0
    patched: int = 0
    fixes_by_type: Counter = field(default_factory=Counter)
    deferred: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class DeduplicationResult:
    groups: int = 0
    quarantined: int = 0


class MoviesStage:
    def __init__(self, repository: RepositoryGraphQLClient, settings: Settings) -> None:
        self._repo = repository
        self._read_size = settings.repository_read_batch_size
        self._write_size = settings.repository_write_batch_size

    async def normalize(self, run_id: str) -> NormalizationResult:
        """Fase 1: aplica las reglas puras a toda la colección y audita cada corrección.

        La auditoría se escribe antes que el parche: si el proceso se corta entre ambos,
        la siguiente corrida (mismo `runId`) vuelve a detectar el cambio, reescribe la
        misma entrada de forma idempotente y aplica el parche.
        """
        result = NormalizationResult()
        pending: list[MovieEvaluation] = []
        after_id: str | None = None

        while True:
            batch = await self._repo.raw_movies_batch(after_id, self._read_size)
            for raw in batch.items:
                result.scanned += 1
                evaluation = evaluate_movie(raw)
                if evaluation.deferred:
                    result.deferred[evaluation.movie_id] = list(evaluation.deferred)
                if evaluation.changes:
                    pending.append(evaluation)
                if len(pending) >= self._write_size:
                    await self._flush(run_id, pending, result)
                    pending = []
            if not batch.has_more or batch.next_cursor is None:
                break
            after_id = batch.next_cursor

        if pending:
            await self._flush(run_id, pending, result)
        logger.info(
            "Fase 1 completada: %d películas revisadas, %d corregidas, %d delegadas al LLM",
            result.scanned,
            result.patched,
            len(result.deferred),
        )
        return result

    async def _flush(
        self, run_id: str, evaluations: list[MovieEvaluation], result: NormalizationResult
    ) -> None:
        entries: list[dict[str, Any]] = []
        patches: list[dict[str, Any]] = []
        for evaluation in evaluations:
            patch = evaluation.to_patch()
            if patch is None:
                continue
            patches.append(patch)
            for change in evaluation.changes:
                entries.append(
                    audit_entry(
                        run_id=run_id,
                        anomaly_type=change.anomaly_type,
                        collection="movies",
                        document_id=evaluation.movie_id,
                        field=change.field,
                        before=change.before,
                        after=change.after,
                        reason=change.reason,
                        status="fixed",
                        label=evaluation.label,
                    )
                )
                result.fixes_by_type[change.anomaly_type] += 1
        await write_in_chunks(self._repo, entries, self._write_size)
        await self._repo.bulk_curate_movies(patches)
        result.patched += len(patches)

    async def deduplicate(self, run_id: str) -> DeduplicationResult:
        """Fase 2: conserva una película canónica por `(título, año)` y pone el resto en cuarentena."""
        groups: dict[tuple[str, Any], list[dict[str, Any]]] = {}
        after_id: str | None = None
        while True:
            batch = await self._repo.raw_movies_batch(after_id, self._read_size)
            for raw in batch.items:
                key = duplicate_key(raw)
                if key is not None:
                    groups.setdefault(key, []).append(raw)
            if not batch.has_more or batch.next_cursor is None:
                break
            after_id = batch.next_cursor

        result = DeduplicationResult()
        entries: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []
        for group in groups.values():
            if len(group) < 2:
                continue
            result.groups += 1
            canonical = pick_canonical(group)
            canonical_id = movie_id_of(canonical)
            for raw in group:
                duplicate_id = movie_id_of(raw)
                if duplicate_id == canonical_id:
                    continue
                reason = (
                    f"Duplicado por título y año de la película {canonical_id}; "
                    "se conservó la versión con más información."
                )
                items.append(
                    {
                        "id": duplicate_id,
                        "reason": reason,
                        "canonicalMovieId": canonical_id,
                        "runId": run_id,
                    }
                )
                entries.append(
                    audit_entry(
                        run_id=run_id,
                        anomaly_type="duplicate_movie",
                        collection="movies",
                        document_id=duplicate_id,
                        field="_id",
                        before={"title": raw.get("title"), "year": raw.get("year")},
                        after={"canonicalMovieId": canonical_id},
                        reason=reason,
                        status="quarantined",
                        label=canonical.get("title"),
                    )
                )

        await write_in_chunks(self._repo, entries, self._write_size)
        for start in range(0, len(items), self._write_size):
            res = await self._repo.quarantine_movies(items[start : start + self._write_size])
            result.quarantined += int(res.get("quarantinedCount") or 0)
        logger.info(
            "Fase 2 completada: %d grupos duplicados, %d películas en cuarentena",
            result.groups,
            result.quarantined,
        )
        return result
