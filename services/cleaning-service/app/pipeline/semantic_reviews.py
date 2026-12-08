"""Fase 5b: inferencia de calificaciones `1..5` para reseñas con `rating: null`."""

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from app.clients.repository_mcp import McpSession
from app.config import Settings
from app.llm.base import LLMProvider, LLMResponseError
from app.llm.cache import InferenceCache, ReviewDecision, normalize_comment
from app.llm.prompts import build_reviews_prompt, decisions_by_id

logger = logging.getLogger(__name__)


@dataclass
class SemanticReviewsResult:
    reviews: int = 0
    inferred: int = 0
    removed: int = 0
    llm_calls: int = 0
    cache_hits: int = 0
    rejected: int = 0


def parse_decision(raw: Any) -> ReviewDecision | None:
    """Valida una decisión del modelo; `None` si no cumple el contrato (se reintenta)."""
    if not isinstance(raw, dict):
        return None
    action = raw.get("action")
    rating = raw.get("rating")
    justification = str(raw.get("justification") or "").strip() or "Sin justificación del modelo."
    if action == "infer_rating":
        if isinstance(rating, int) and not isinstance(rating, bool) and 1 <= rating <= 5:
            return ReviewDecision("infer_rating", rating, None, justification)
        return None
    if action == "remove_review":
        return ReviewDecision("remove_review", None, None, justification)
    return None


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
        by_local_id = {str(index): item for index, item in enumerate(chunk, start=1)}
        prompt = build_reviews_prompt(
            [(local_id, item.get("movie_title"), str(item.get("comment") or "")) for local_id, item in by_local_id.items()]
        )
        result.llm_calls += 1
        try:
            answer = await self._llm.generate_json(prompt)
        except LLMResponseError as exc:
            logger.warning("Lote de reseñas sin respuesta válida del LLM: %s", exc)
            return chunk
        decisions = decisions_by_id(answer)
        unresolved: list[dict[str, Any]] = []
        for local_id, item in by_local_id.items():
            decision = parse_decision(decisions.get(local_id))
            if decision is None:
                unresolved.append(item)
                continue
            self._cache.put(str(item.get("comment") or ""), decision)
        return unresolved
