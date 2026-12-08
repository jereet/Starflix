"""Fase 5b: inferencia de calificaciones `1..5` para reseñas con `rating: null`."""

import logging
from dataclasses import dataclass
from typing import Any

from app.clients.repository_mcp import McpSession
from app.config import Settings
from app.llm.base import LLMProvider, LLMResponseError
from app.llm.cache import InferenceCache, ReviewDecision, normalize_comment
from app.llm.prompts import REVIEWS_SCHEMA, REVIEWS_SYSTEM, render_items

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
    confidence = raw.get("confidence")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        confidence = None
    elif not 0 <= confidence <= 1:
        confidence = None
    if action == "infer_rating":
        if isinstance(rating, int) and not isinstance(rating, bool) and 1 <= rating <= 5:
            return ReviewDecision("infer_rating", rating, confidence, justification)
        return None
    if action == "remove_review":
        return ReviewDecision("remove_review", None, confidence, justification)
    return None


class SemanticReviewsStage:
    def __init__(self, llm: LLMProvider, settings: Settings) -> None:
        self._llm = llm
        self._batch = settings.llm_batch_size
        self._mcp_batch = settings.mcp_batch_size
        self._max_retries = settings.llm_max_retries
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
            unresolved: list[dict[str, Any]] = []
            for start in range(0, len(pending), self._batch):
                chunk = pending[start : start + self._batch]
                unresolved.extend(await self._infer_chunk(chunk, result))
            pending = unresolved

    async def _infer_chunk(
        self, chunk: list[dict[str, Any]], result: SemanticReviewsResult
    ) -> list[dict[str, Any]]:
        prompt_items = [
            {"id": item["id"], "movie": item.get("movie_title"), "comment": item.get("comment")}
            for item in chunk
        ]
        result.llm_calls += 1
        try:
            answer = await self._llm.generate_json(
                REVIEWS_SYSTEM, render_items(prompt_items), REVIEWS_SCHEMA
            )
        except LLMResponseError as exc:
            logger.warning("Lote de reseñas sin respuesta válida del LLM: %s", exc)
            return chunk
        by_id = {item["id"]: item for item in chunk}
        resolved: set[str] = set()
        for raw in answer.get("decisions") or []:
            item = by_id.get(str(raw.get("id"))) if isinstance(raw, dict) else None
            decision = parse_decision(raw)
            if item is None or decision is None:
                continue
            self._cache.put(str(item.get("comment") or ""), decision)
            resolved.add(item["id"])
        return [item for item in chunk if item["id"] not in resolved]
