"""Fases determinísticas de `reviews`: saneamiento estructural (fase 3) y votos duplicados (fase 4)."""

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.clients.repository_graphql import RepositoryGraphQLClient
from app.config import Settings
from app.pipeline.audit import audit_entry, write_in_chunks
from app.pipeline.movies_rules import movie_id_of
from app.pipeline.reviews_rules import ReviewEvaluation, evaluate_review, pick_surviving_vote

logger = logging.getLogger(__name__)

_QUARANTINE_PAGE_SIZE = 100  # tope de paginación offset de repository


@dataclass
class SanitationResult:
    scanned: int = 0
    removed: int = 0
    patched: int = 0
    by_type: Counter = field(default_factory=Counter)


@dataclass
class ConsolidationResult:
    groups: int = 0
    removed: int = 0


class ReviewsStage:
    def __init__(self, repository: RepositoryGraphQLClient, settings: Settings) -> None:
        self._repo = repository
        self._read_size = settings.repository_read_batch_size
        self._write_size = settings.repository_write_batch_size

    async def _movie_ids(self) -> set[str]:
        ids: set[str] = set()
        after_id: str | None = None
        while True:
            batch = await self._repo.raw_movies_batch(after_id, self._read_size)
            ids.update(movie_id_of(raw) for raw in batch.items)
            if not batch.has_more or batch.next_cursor is None:
                return ids
            after_id = batch.next_cursor

    async def _redirects(self) -> dict[str, str]:
        """`copia en cuarentena → película canónica`, leído de `movies_quarantine` (D2).

        Se lee de la colección y no del resultado en memoria de la fase 2 para que una
        corrida reanudada después de la deduplicación siga reasignando las reseñas.
        """
        redirects: dict[str, str] = {}
        page = 1
        while True:
            result = await self._repo.quarantined_movies(page, _QUARANTINE_PAGE_SIZE)
            for item in result.get("items") or []:
                raw = item.get("raw") or {}
                meta = raw.get("_quarantine") or {}
                canonical = meta.get("canonicalMovieId")
                if isinstance(canonical, str) and canonical:
                    redirects[str(item["id"])] = canonical
            if not result.get("hasNextPage"):
                return redirects
            page += 1

    async def sanitize(self, run_id: str, now: datetime | None = None) -> SanitationResult:
        """Fase 3: reasignación de duplicadas, huérfanas, usuarios, spam, fechas y ratings."""
        moment = now or datetime.now(timezone.utc)
        movie_ids = await self._movie_ids()
        redirects = await self._redirects()
        result = SanitationResult()
        pending: list[ReviewEvaluation] = []
        after_id: str | None = None

        while True:
            batch = await self._repo.raw_reviews_batch(after_id, self._read_size)
            for raw in batch.items:
                result.scanned += 1
                evaluation = evaluate_review(raw, movie_ids, moment, redirects)
                if evaluation.removal is not None or evaluation.changes:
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
            "Fase 3 completada: %d reseñas revisadas, %d eliminadas, %d corregidas",
            result.scanned,
            result.removed,
            result.patched,
        )
        return result

    async def _flush(
        self, run_id: str, evaluations: list[ReviewEvaluation], result: SanitationResult
    ) -> None:
        entries: list[dict[str, Any]] = []
        patches: list[dict[str, Any]] = []
        delete_ids: list[str] = []
        for evaluation in evaluations:
            label = evaluation.user_id if isinstance(evaluation.user_id, str) else None
            if evaluation.removal is not None:
                change = evaluation.removal
                delete_ids.append(evaluation.review_id)
                entries.append(_entry(run_id, evaluation.review_id, change, "removed", label))
                result.by_type[change.anomaly_type] += 1
                continue
            patch = evaluation.to_patch()
            if patch is not None:
                patches.append(patch)
                for change in evaluation.changes:
                    entries.append(_entry(run_id, evaluation.review_id, change, "fixed", label))
                    result.by_type[change.anomaly_type] += 1

        await write_in_chunks(self._repo, entries, self._write_size)
        await self._repo.bulk_curate_reviews(patches=patches, delete_ids=delete_ids)
        result.removed += len(delete_ids)
        result.patched += len(patches)


    async def consolidate_votes(self, run_id: str) -> ConsolidationResult:
        """Fase 4: deja un único voto por `(user_id, movie_id)` para habilitar el índice único."""
        groups: dict[tuple[Any, str], list[dict[str, Any]]] = {}
        after_id: str | None = None
        while True:
            batch = await self._repo.raw_reviews_batch(after_id, self._read_size)
            for raw in batch.items:
                key = (raw.get("user_id"), movie_id_of({"_id": raw.get("movie_id")}))
                groups.setdefault(key, []).append(raw)
            if not batch.has_more or batch.next_cursor is None:
                break
            after_id = batch.next_cursor

        result = ConsolidationResult()
        entries: list[dict[str, Any]] = []
        delete_ids: list[str] = []
        for (user_id, movie_id), group in groups.items():
            if len(group) < 2:
                continue
            result.groups += 1
            survivor = pick_surviving_vote(group)
            survivor_id = movie_id_of(survivor)
            reason = (
                f"{len(group)} votos del mismo usuario sobre la película {movie_id}; "
                f"se conservó {survivor_id} (rating válido, fecha más reciente, comentario más largo)."
            )
            for raw in group:
                review_id = movie_id_of(raw)
                if review_id == survivor_id:
                    continue
                delete_ids.append(review_id)
                entries.append(
                    audit_entry(
                        run_id=run_id,
                        anomaly_type="duplicate_vote",
                        collection="reviews",
                        document_id=review_id,
                        field="user_id,movie_id",
                        before={"rating": raw.get("rating"), "date": raw.get("date"), "comment": raw.get("comment")},
                        after={"keptReviewId": survivor_id},
                        reason=reason,
                        status="removed",
                        label=user_id if isinstance(user_id, str) else None,
                    )
                )

        await write_in_chunks(self._repo, entries, self._write_size)
        for start in range(0, len(delete_ids), self._write_size):
            await self._repo.bulk_curate_reviews(delete_ids=delete_ids[start : start + self._write_size])
        result.removed = len(delete_ids)
        logger.info(
            "Fase 4 completada: %d pares duplicados, %d votos consolidados",
            result.groups,
            result.removed,
        )
        return result


def _entry(run_id: str, review_id: str, change, status: str, label: str | None) -> dict[str, Any]:
    return audit_entry(
        run_id=run_id,
        anomaly_type=change.anomaly_type,
        collection="reviews",
        document_id=review_id,
        field=change.field,
        before=change.before,
        after=change.after,
        reason=change.reason,
        status=status,
        label=label,
    )
