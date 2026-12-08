"""Fase 5b: inferencia de calificaciones `1..5` para reseñas con `rating: null`."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from app.clients.repository_mcp import McpSession
from app.config import Settings
from app.llm.base import LLMProvider, LLMResponseError
from app.llm.cache import InferenceCache, ReviewDecision, normalize_comment
from app.llm.prompts import REVIEWS_SYSTEM, SENTIMENT_LABELS, render_reviews, reviews_schema

logger = logging.getLogger(__name__)


@dataclass
class SemanticReviewsResult:
    reviews: int = 0
    inferred: int = 0
    removed: int = 0
    llm_calls: int = 0
    cache_hits: int = 0
    rejected: int = 0


def label_to_decision(label: Any) -> ReviewDecision | None:
    """Convierte la etiqueta de sentimiento del modelo en una decisión; `None` si no es válida."""
    if not isinstance(label, str) or label not in SENTIMENT_LABELS:
        return None
    rating = SENTIMENT_LABELS[label]
    if rating is None:
        return ReviewDecision(
            "remove_review",
            None,
            None,
            "El modelo clasificó el comentario como «sin opinión»: no permite inferir una calificación.",
        )
    return ReviewDecision(
        "infer_rating",
        rating,
        None,
        f"El modelo clasificó la opinión como «{label}», equivalente a {rating} estrellas.",
    )


class SemanticReviewsStage:
    def __init__(self, llm: LLMProvider, settings: Settings) -> None:
        self._llm = llm
        self._batch = settings.llm_batch_size
        self._mcp_batch = settings.mcp_batch_size
        self._max_retries = settings.llm_max_retries
        self._concurrency = settings.llm_concurrency
        self._cache = InferenceCache()

    async def run(self, session: McpSession, run_id: str) -> SemanticReviewsResult:
        result = SemanticReviewsResult()
        after_id: str | None = None
        while True:
            page = await session.get_unrated_reviews_batch(after_id, self._mcp_batch)
            items = page.get("items") or []
            if items:
                await self._resolve_page(session, run_id, items, result)
            after_id = page.get("next_cursor")
            if not page.get("has_more") or not after_id:
                break
        logger.info(
            "Fase 5b completada: %d reseñas, %d inferidas, %d eliminadas, %d llamadas al LLM, %d aciertos de caché",
            result.reviews,
            result.inferred,
            result.removed,
            result.llm_calls,
            result.cache_hits,
        )
        return result

    async def _resolve_page(
        self, session: McpSession, run_id: str, items: list[dict[str, Any]], result: SemanticReviewsResult
    ) -> None:
        result.reviews += len(items)
        missing: dict[str, dict[str, Any]] = {}
        for item in items:
            comment = str(item.get("comment") or "")
            if self._cache.get(comment) is None:
                missing.setdefault(normalize_comment(comment), item)

        # Reseñas resueltas sin consulta propia: caché de lotes previos o texto repetido en el lote.
        result.cache_hits += len(items) - len(missing)
        await self._infer_unique(list(missing.values()), result)

        decisions: list[dict[str, Any]] = []
        for item in items:
            decision = self._cache.get(str(item.get("comment") or ""))
            if decision is None:
                decision = ReviewDecision(
                    "remove_review",
                    None,
                    None,
                    f"El modelo no devolvió una calificación válida tras {self._max_retries + 1} intentos.",
                )
            decisions.append(
                {
                    "review_id": item["id"],
                    "action": decision.action,
                    "rating": decision.rating,
                    "anomaly_type": "llm_rating_inference",
                    "justification": decision.justification,
                    "confidence": decision.confidence,
                }
            )
            if decision.action == "infer_rating":
                result.inferred += 1
            else:
                result.removed += 1

        applied = await session.apply_review_inferences(run_id, self._llm.model, decisions)
        result.rejected += len(applied.get("rejected") or [])

    async def _infer_unique(self, items: list[dict[str, Any]], result: SemanticReviewsResult) -> None:
        pending = items
        for _attempt in range(self._max_retries + 1):
            if not pending:
                return
            chunks = [pending[i : i + self._batch] for i in range(0, len(pending), self._batch)]
            # Hasta LLM_CONCURRENCY lotes en vuelo: el proveedor procesa varias secuencias a la vez.
            semaphore = asyncio.Semaphore(self._concurrency)

            async def infer(chunk: list[dict[str, Any]]) -> list[dict[str, Any]]:
                async with semaphore:
                    return await self._infer_chunk(chunk, result)

            results = await asyncio.gather(*(infer(chunk) for chunk in chunks))
            pending = [item for unresolved in results for item in unresolved]

    async def _infer_chunk(
        self, chunk: list[dict[str, Any]], result: SemanticReviewsResult
    ) -> list[dict[str, Any]]:
        result.llm_calls += 1
        try:
            answer = await self._llm.generate_json(
                REVIEWS_SYSTEM, render_reviews(chunk), reviews_schema(len(chunk))
            )
        except LLMResponseError as exc:
            logger.warning("Lote de reseñas sin respuesta válida del LLM: %s", exc)
            return chunk
        labels = answer.get("labels")
        if not isinstance(labels, list) or len(labels) != len(chunk):
            logger.warning("El LLM devolvió %s etiquetas para %d reseñas", _len(labels), len(chunk))
            return chunk
        unresolved: list[dict[str, Any]] = []
        for item, label in zip(chunk, labels):
            decision = label_to_decision(label)
            if decision is None:
                unresolved.append(item)
                continue
            self._cache.put(str(item.get("comment") or ""), decision)
        return unresolved


def _len(value: Any) -> str:
    return str(len(value)) if isinstance(value, list) else "ninguna"
