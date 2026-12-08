import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response

from app.api.audit import build_audit_router
from app.api.health import build_health_router
from app.clients.rabbitmq import AMQPEventPublisher
from app.clients.repository_graphql import RepositoryGraphQLClient
from app.clients.repository_mcp import RepositoryMCPClient
from app.config import Settings, get_settings
from app.errors import register_exception_handlers
from app.llm.ollama import OllamaProvider
from app.logging_config import configure_logging
from app.pipeline.coordinator import CurationCoordinator


def create_app(
    settings: Settings | None = None,
    repository: RepositoryGraphQLClient | None = None,
    coordinator: CurationCoordinator | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    repo = repository or RepositoryGraphQLClient(cfg)
    llm = OllamaProvider(cfg)
    coord = coordinator or CurationCoordinator(
        cfg, repo, RepositoryMCPClient(cfg), llm, AMQPEventPublisher(cfg)
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        coord.start()
        try:
            yield
        finally:
            await coord.stop()
            await llm.close()
            await repo.close()

    application = FastAPI(
        title="Starflix Cleaning Service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    register_exception_handlers(application)

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:
        req_id = (request.headers.get("X-Request-Id") or "").strip() or str(uuid.uuid4())
        response: Response = await call_next(request)
        response.headers["X-Request-Id"] = req_id
        return response

    application.include_router(build_health_router(coord))
    application.include_router(build_audit_router(repo))
    return application


app = create_app()
