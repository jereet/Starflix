"""Fases determinísticas de `reviews`: saneamiento estructural (fase 3)."""

import logging
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.clients.repository_graphql import RepositoryGraphQLClient
from app.config import Settings
from app.pipeline.audit import audit_entry, write_in_chunks
from app.pipeline.movies_rules import movie_id_of
from app.pipeline.reviews_rules import ReviewEvaluation, evaluate_review

logger = logging.getLogger(__name__)


@dataclass
class SanitationResult:
    scanned: int = 0
    removed: int = 0
    patched: int = 0
    by_type: Counter = field(default_factory=Counter)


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

    async def sanitize(self, run_id: str, now: datetime | None = None) -> SanitationResult:
        """Fase 3: huérfanas, usuarios inválidos, spam, fechas y ratings."""
        moment = now or datetime.now(timezone.utc)
        movie_ids = await self._movie_ids()
        result = SanitationResult()
        pending: list[ReviewEvaluation] = []
        after_id: str | None = None

        while True:
            batch = await self._repo.raw_reviews_batch(after_id, self._read_size)
            for raw in batch.items:
                result.scanned += 1
                evaluation = evaluate_review(raw, movie_ids, moment)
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
