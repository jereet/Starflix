"""Endpoint GET /health de ai-service."""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request

from app.clients.repository_cache import TranslationCacheClient
from app.config import Settings
from app.errors import RepositoryUnavailableError
from app.llm.base import TranslationProvider

router = APIRouter()

HealthChecker = Callable[[], Awaitable[bool]]


def _llm_health_status(
    settings: Settings,
    provider: TranslationProvider | None,
) -> str:
    if settings.llm_provider == "mock":
        return "mock"
    if provider is not None:
        return "configured" if provider.is_configured else "unconfigured"
    return "configured" if settings.gemini_api_key_value else "unconfigured"


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Informa salud de ai-service, conectividad con repository y estado del proveedor LLM."""
    settings: Settings = request.app.state.settings
    custom_checker: HealthChecker | None = getattr(
        request.app.state,
        "repository_health_check",
        None,
    )
    cache_client: TranslationCacheClient | None = getattr(
        request.app.state,
        "cache_client",
        None,
    )
    translation_provider: TranslationProvider | None = getattr(
        request.app.state,
        "translation_provider",
        None,
    )

    repo_status = "mock" if settings.repository_mode == "mock" else "connected"
    if custom_checker is not None:
        repo_ok = await custom_checker()
    elif cache_client is not None:
        repo_ok = await cache_client.check_health()
    else:
        repo_ok = settings.repository_mode == "mock"

    if not repo_ok:
        raise RepositoryUnavailableError(
            "El servicio de persistencia (repository) no está disponible."
        )

    model_name = (
        translation_provider.model if translation_provider is not None else settings.ai_llm_model
    )
    return {
        "status": "ok",
        "service": "ai-service",
        "repository": repo_status,
        "llm": {
            "provider": settings.llm_provider,
            "model": model_name,
            "status": _llm_health_status(settings, translation_provider),
        },
    }
