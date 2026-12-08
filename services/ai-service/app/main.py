"""Punto de entrada y factory de la aplicación FastAPI para ai-service."""

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Protocol

from fastapi import FastAPI, Request, Response

from app.api.chat import router as chat_router
from app.api.health import HealthChecker
from app.api.health import router as health_router
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.logging_config import configure_logging

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-Id"


class AsyncCloseable(Protocol):
    async def close(self) -> None: ...


def create_app(
    settings: Settings | None = None,
    repository_health_check: HealthChecker | None = None,
) -> FastAPI:
    """Construye la aplicación FastAPI con configuración inyectable y cierre limpio."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        application.state.settings = resolved_settings
        application.state.repository_health_check = repository_health_check
        application.state.closeables = []
        logger.info(
            "ai-service iniciado",
            extra={
                "host": resolved_settings.host,
                "port": resolved_settings.port,
                "repository_mode": resolved_settings.repository_mode,
                "llm_provider": resolved_settings.llm_provider,
                "llm_model": resolved_settings.ai_llm_model,
                "supported_languages": list(resolved_settings.supported_languages),
            },
        )
        try:
            yield
        finally:
            closeables: list[AsyncCloseable] = getattr(application.state, "closeables", [])
            for resource in closeables:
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
    application.include_router(chat_router)

    return application


app = create_app()
