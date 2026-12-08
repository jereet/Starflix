"""Endpoint GET /health de ai-service."""

from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from fastapi import APIRouter, Request

from app.config import Settings
from app.errors import RepositoryUnavailableError

router = APIRouter()

HealthChecker = Callable[[], Awaitable[bool]]


async def default_repository_health_check(settings: Settings) -> bool:
    """Verifica disponibilidad de repository sin consumir recursos de LLM."""
    if settings.repository_mode == "mock":
        return True
    timeout_s = min(settings.repository_timeout_ms / 1000.0, 5.0)
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            response = await client.get(settings.repository_health_url)
            return response.status_code == 200
    except httpx.HTTPError:
        return False


def _llm_health_status(settings: Settings) -> str:
    if settings.llm_provider == "mock":
        return "mock"
    if settings.gemini_api_key_value:
        return "configured"
    return "unconfigured"


@router.get("/health")
async def health(request: Request) -> dict[str, Any]:
    """Informa salud de ai-service, conectividad con repository y estado del proveedor LLM."""
    settings: Settings = request.app.state.settings
    custom_checker: HealthChecker | None = getattr(
        request.app.state,
        "repository_health_check",
        None,
    )

    if custom_checker is not None:
        repo_ok = await custom_checker()
        repo_status = "mock" if settings.repository_mode == "mock" else "connected"
    elif settings.repository_mode == "mock":
        repo_ok = True
        repo_status = "mock"
    else:
        repo_ok = await default_repository_health_check(settings)
        repo_status = "connected"

    if not repo_ok:
        raise RepositoryUnavailableError(
            "El servicio de persistencia (repository) no está disponible."
        )

    return {
        "status": "ok",
        "service": "ai-service",
        "repository": repo_status,
        "llm": {
            "provider": settings.llm_provider,
            "model": settings.ai_llm_model,
            "status": _llm_health_status(settings),
        },
    }
