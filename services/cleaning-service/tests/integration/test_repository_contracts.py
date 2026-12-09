"""Pruebas de integración de solo lectura contra un repository real.

Se ejecutan solo si se define `CLEANING_IT_REPOSITORY_URL` (por ejemplo,
`http://localhost:8000` con el puerto de repository publicado o desde un contenedor
en `backend_net`). No modifican datos: validan que las operaciones que usa el
pipeline existan y respondan con la forma esperada.
"""

import os
from datetime import datetime, timezone

import httpx
import pytest

from app.api.audit import ANOMALY_TYPES
from app.clients.repository_graphql import RepositoryGraphQLClient
from app.clients.repository_mcp import RepositoryMCPClient
from app.config import Settings
from app.main import create_app
from app.pipeline.movies_rules import evaluate_movie
from app.pipeline.reviews_rules import evaluate_review

REPOSITORY_URL = os.getenv("CLEANING_IT_REPOSITORY_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not REPOSITORY_URL, reason="CLEANING_IT_REPOSITORY_URL no definido"),
]


def _settings() -> Settings:
    return Settings(repository_url=REPOSITORY_URL or "http://localhost:8000")


async def test_graphql_estado_y_lotes_crudos():
    client = RepositoryGraphQLClient(_settings())
    try:
        state = await client.get_system_state()
        assert state.status in {"pending", "running", "done", "degraded"}

        movies = await client.raw_movies_batch(None, 50)
        assert movies.items and "_id" in movies.items[0]
        for raw in movies.items:
            evaluate_movie(raw)  # las reglas aceptan cualquier documento real

        reviews = await client.raw_reviews_batch(None, 50)
        movie_ids = {r["movie_id"]["$oid"] for r in reviews.items}
        for raw in reviews.items:
            evaluate_review(raw, movie_ids, datetime.now(timezone.utc))
    finally:
        await client.close()


async def test_mcp_snapshot_y_lotes():
    mcp = RepositoryMCPClient(_settings())
    async with mcp.connect() as session:
        snapshot = await session.get_curation_snapshot()
        assert {"curation_status", "movies_total", "reviews_total"} <= set(snapshot)
        movies = await session.get_anomalous_movies_batch(None, 5)
        assert "items" in movies and "has_more" in movies
        unrated = await session.get_unrated_reviews_batch(None, 5)
        assert "items" in unrated


async def test_rutas_de_auditoria_contra_repository_real():
    settings = _settings()
    repository = RepositoryGraphQLClient(settings)
    app = create_app(settings, repository=repository)
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            summary = await client.get("/internal/audit/summary")
            assert summary.status_code == 200
            assert set(summary.json()["byType"]) == set(ANOMALY_TYPES)
            assert set(summary.json()["byTypeAndStatus"]) == set(ANOMALY_TYPES)

            entries = await client.get("/internal/audit/entries", params={"limit": 5})
            assert entries.status_code == 200
            body = entries.json()
            assert body["limit"] == 5 and len(body["items"]) <= 5
    finally:
        await repository.close()
