"""Endpoint GET /health de ai-service."""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request

from app.clients.repository_cache import TranslationCacheClient
from app.errors import RepositoryUnavailableError
from app.llm.base import TranslationProvider

router = APIRouter()

HealthChecker = Callable[[], Awaitable[bool]]


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Informa salud de ai-service, conectividad con repository y configuración del LLM."""
    custom_checker: HealthChecker | None = request.app.state.repository_health_check
    cache_client: TranslationCacheClient = request.app.state.cache_client
    provider: TranslationProvider = request.app.state.translation_provider

    repo_ok = (
        await custom_checker() if custom_checker is not None else await cache_client.check_health()
    )
    if not repo_ok:
        raise RepositoryUnavailableError(
            "El servicio de persistencia (repository) no está disponible."
        )

    return {
        "status": "ok",
        "service": "ai-service",
        "repository": "connected",
        "llm": {
            "provider": "gemini",
            "model": provider.model,
            "status": "configured" if provider.is_configured else "unconfigured",
        },
    }
