"""Punto de entrada y factory de la aplicación FastAPI para ai-service."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI, Request, Response

from app.api.health import HealthChecker
from app.api.health import router as health_router
from app.api.translate import router as translate_router
from app.clients.repository_cache import GraphqlTranslationCacheClient, TranslationCacheClient
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.llm import GeminiTranslationProvider, TranslationProvider
from app.logging_config import configure_logging
from app.services.translation_service import TranslationService

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"


class AsyncCloseable(Protocol):
    async def close(self) -> None: ...


def create_app(
    settings: Settings | None = None,
    *,
    cache_client: TranslationCacheClient | None = None,
    translation_provider: TranslationProvider | None = None,
    translation_service: TranslationService | None = None,
    repository_health_check: HealthChecker | None = None,
) -> FastAPI:
    """Construye la aplicación FastAPI.

    En runtime usa siempre el cliente GraphQL de repository y el proveedor Gemini reales;
    los parámetros inyectables existen solo para que los tests usen dobles en memoria.
    """
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    owns_cache_client = cache_client is None
    resolved_cache_client = cache_client or GraphqlTranslationCacheClient(resolved_settings)

    owns_provider = translation_provider is None
    resolved_provider = translation_provider or GeminiTranslationProvider(resolved_settings)

    resolved_service = translation_service or TranslationService(
        resolved_settings,
        resolved_cache_client,
        resolved_provider,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = resolved_settings
        application.state.cache_client = resolved_cache_client
        application.state.translation_provider = resolved_provider
        application.state.translation_service = resolved_service
        application.state.repository_health_check = repository_health_check
        closeables: list[AsyncCloseable] = []
        if owns_cache_client:
            closeables.append(resolved_cache_client)
        if owns_provider:
            closeables.append(resolved_provider)
        application.state.closeables = closeables
        logger.info(
            "ai-service iniciado",
            extra={
                "host": resolved_settings.host,
                "port": resolved_settings.port,
                "llm_model": resolved_provider.model,
                "llm_configured": resolved_provider.is_configured,
                "supported_languages": list(resolved_settings.supported_languages),
            },
        )
        try:
            yield
        finally:
            for resource in getattr(application.state, "closeables", []):
                try:
                    await resource.close()
                except Exception:
                    logger.warning("Error cerrando recurso en shutdown", exc_info=True)
            logger.info("ai-service detenido")

    application = FastAPI(
        title="Starflix AI Service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.cache_client = resolved_cache_client
    application.state.translation_provider = resolved_provider
    application.state.translation_service = resolved_service
    application.state.repository_health_check = repository_health_check

    @application.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER, "").strip()
        request_id = incoming or uuid.uuid4().hex
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response

    register_exception_handlers(application)
    application.include_router(health_router)
    application.include_router(translate_router)

    return application


app = create_app()
