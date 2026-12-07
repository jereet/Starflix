import asyncio
from collections.abc import AsyncIterator
import os

from httpx import ASGITransport, AsyncClient
import pytest

from app.config import Settings
from app.db import DatabaseManager


def get_test_mongo_uri() -> str:
    return os.getenv("TEST_MONGO_URI", os.getenv("MONGO_URI", "mongodb://mongodb:27017"))


def get_test_db_name() -> str:
    return os.getenv("TEST_MONGO_DB", "peliculas-proyectos-test")


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        mongo_uri=get_test_mongo_uri(),
        mongo_db=get_test_db_name(),
        server_selection_timeout_ms=2000,
    )


@pytest.fixture
async def test_db(test_settings: Settings) -> AsyncIterator[DatabaseManager]:
    manager = DatabaseManager(test_settings)
    manager.connect()
    if not await manager.ping():
        await manager.close()
        pytest.skip("MongoDB de pruebas no disponible")
    await manager.client.drop_database(test_settings.mongo_db)
    try:
        yield manager
    finally:
        await manager.client.drop_database(test_settings.mongo_db)
        await manager.close()


@pytest.fixture
async def graphql_client(
    test_settings: Settings,
    test_db: DatabaseManager,
) -> AsyncIterator[AsyncClient]:
    from app.main import create_app

    app = create_app(settings=test_settings)
    started = asyncio.Event()
    stop = asyncio.Event()
    startup_error: list[BaseException] = []

    async def _run_lifespan() -> None:
        try:
            async with app.router.lifespan_context(app):
                started.set()
                await stop.wait()
        except BaseException as exc:
            startup_error.append(exc)
            started.set()

    lifespan_task = asyncio.create_task(_run_lifespan())
    await started.wait()
    if startup_error:
        await lifespan_task
        raise startup_error[0]

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
    finally:
        stop.set()
        await lifespan_task
