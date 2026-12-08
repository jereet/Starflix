"""Endpoint interno POST /internal/ai/translate de ai-service."""

import logging

from fastapi import APIRouter, Request

from app.schemas.translate import (
    TranslateBatchResponse,
    TranslateRequest,
    TranslateSingleResponse,
)
from app.services.translation_service import TranslationService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/internal/ai/translate",
    response_model=TranslateSingleResponse | TranslateBatchResponse,
    response_model_by_alias=True,
)
async def translate(
    payload: TranslateRequest,
    request: Request,
) -> TranslateSingleResponse | TranslateBatchResponse:
    """Traduce una sinopsis individual o un lote de reseñas con caché persistida en repository."""
    service: TranslationService = request.app.state.translation_service
    request_id: str | None = getattr(request.state, "request_id", None)

    result = await service.translate(payload, request_id=request_id)

    if isinstance(result, TranslateSingleResponse):
        cached_count = 1 if result.cached else 0
        items_count = 1
        mode = "single"
    else:
        cached_count = result.cached_count
        items_count = len(result.translations)
        mode = "batch"

    logger.info(
        "Solicitud de traducción completada",
        extra={
            "request_id": request_id,
            "mode": mode,
            "target_language": result.target_language,
            "items_count": items_count,
            "cached_count": cached_count,
            "model": result.model,
        },
    )
    return result
