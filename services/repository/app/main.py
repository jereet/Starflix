from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from strawberry.fastapi import GraphQLRouter

from app.config import Settings, get_settings
from app.db import DatabaseManager, GraphQLContext
from app.mcp.server import create_mcp_server
from app.schema import schema


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    db_manager = DatabaseManager(resolved_settings)
    mcp_server = create_mcp_server(db_manager, resolved_settings)
    mcp_app = mcp_server.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        db_manager.connect()
        try:
            async with mcp_server.session_manager.run():
                yield
        finally:
            await db_manager.close()

    app = FastAPI(
        title="Starflix Repository",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.db_manager = db_manager
    app.state.mcp_server = mcp_server

    @app.get("/health")
    async def health() -> JSONResponse:
        if await db_manager.ping():
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={"status": "ok", "database": "connected"},
            )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": {
                    "code": "DATABASE_UNAVAILABLE",
                    "message": "No hay conexión disponible con MongoDB.",
                }
            },
        )

    async def get_context() -> GraphQLContext:
        return GraphQLContext(db_manager=db_manager, settings=resolved_settings)

    graphql_router: GraphQLRouter[GraphQLContext, None] = GraphQLRouter(
        schema,
        context_getter=get_context,
        graphql_ide="graphiql" if resolved_settings.graphql_ide_enabled else None,
    )
    app.include_router(graphql_router, prefix="/internal/graphql")
    app.mount("/", mcp_app)

    return app


app = create_app()
