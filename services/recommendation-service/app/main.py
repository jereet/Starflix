from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import uuid

from fastapi import FastAPI, Query, Request, Response
from fastapi.responses import JSONResponse

from app.clients.messaging import AMQPMessagingBus, MessagingBus, MockMessagingBus
from app.clients.repository import (
    GraphQLRepositoryClient,
    MockRepositoryClient,
    RepositoryClient,
)
from app.config import Settings, get_settings
from app.coordinator import RecommendationCoordinator
from app.errors import (
    CODE_ROUTE_NOT_FOUND,
    format_error_body,
    register_exception_handlers,
    validate_limit,
    validate_object_id,
    validate_optional_user_id,
)
from app.schemas import HealthResponse, RecommendationsResponse, SimilarMoviesResponse


def _configure_logging(level_name: str) -> None:
    normalized = "WARNING" if level_name.lower() == "warn" else level_name.upper()
    logging.basicConfig(
        level=getattr(logging, normalized, logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


def create_app(
    settings: Settings | None = None,
    repository_client: RepositoryClient | None = None,
    messaging_bus: MessagingBus | None = None,
) -> FastAPI:
    cfg = settings or get_settings()
    _configure_logging(cfg.log_level)

    repo: RepositoryClient = repository_client or (
        MockRepositoryClient()
        if cfg.repository_mode == "mock"
        else GraphQLRepositoryClient(cfg)
    )
    bus: MessagingBus = messaging_bus or (
        MockMessagingBus() if cfg.rabbitmq_mode == "mock" else AMQPMessagingBus(cfg)
    )
    coordinator = RecommendationCoordinator(cfg, repo, bus)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await coordinator.start()
        try:
            yield
        finally:
            await coordinator.stop()

    application = FastAPI(
        title="Starflix Recommendation Service",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    application.state.coordinator = coordinator
    register_exception_handlers(application)

    @application.middleware("http")
    async def request_id_middleware(request: Request, call_next) -> Response:
        req_id = (request.headers.get("X-Request-Id") or "").strip() or str(uuid.uuid4())
        response: Response = await call_next(request)
        response.headers["X-Request-Id"] = req_id
        return response

    @application.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return coordinator.health_snapshot()

    @application.get("/internal/recommendations", response_model=RecommendationsResponse)
    async def get_recommendations(
        user_id: str | None = Query(default=None, alias="userId"),
        limit: int | None = Query(default=None),
    ) -> RecommendationsResponse:
        validated_user = validate_optional_user_id(user_id)
        validated_limit = validate_limit(
            limit, cfg.default_recommendations_limit, cfg.max_limit
        )
        return coordinator.recommend(user_id=validated_user, limit=validated_limit)

    @application.get(
        "/internal/movies/{movie_id}/similar", response_model=SimilarMoviesResponse
    )
    async def get_similar_movies(
        movie_id: str,
        limit: int | None = Query(default=None),
    ) -> SimilarMoviesResponse:
        validated_movie_id = validate_object_id(movie_id, field_name="id")
        validated_limit = validate_limit(limit, cfg.default_similar_limit, cfg.max_limit)
        return coordinator.similar(movie_id=validated_movie_id, limit=validated_limit)

    @application.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def fallback_not_found(request: Request, full_path: str) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content=format_error_body(
                CODE_ROUTE_NOT_FOUND,
                f"Ruta no encontrada: {request.method} /{full_path}",
            ),
        )

    return application


app = create_app()
