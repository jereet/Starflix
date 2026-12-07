import os

from httpx import ASGITransport, AsyncClient
import pytest

from app.config import Settings
from app.db import DatabaseManager
from app.main import create_app


def _real_settings() -> Settings:
    return Settings(
        mongo_uri=os.getenv("MONGO_URI", "mongodb://mongodb:27017"),
        mongo_db=os.getenv("MONGO_DB", "peliculas-proyectos"),
        server_selection_timeout_ms=3000,
    )


async def test_real_seed_dataset_end_to_end() -> None:
    settings = _real_settings()
    manager = DatabaseManager(settings)
    manager.connect()
    if not await manager.ping():
        await manager.close()
        pytest.skip("MongoDB real no disponible")

    movies_count = await manager.movies.count_documents({})
    reviews_count = await manager.reviews.count_documents({})
    if movies_count < 19000 or reviews_count < 61000:
        await manager.close()
        pytest.skip("El dataset semilla completo no está cargado en MongoDB")

    had_users_before = "users" in await manager.db.list_collection_names()
    await manager.close()

    app = create_app(settings=settings)
    try:
        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # 1. Health endpoint
                health_res = await client.get("/health")
                assert health_res.status_code == 200
                assert health_res.json()["status"] == "ok"

                # 2. Barrido completo de las 19.842 movies vía cursor sin errores GraphQL
                total_movies_seen = 0
                after_id = None
                first_movie_id = None
                while True:
                    res = await client.post(
                        "/internal/graphql",
                        json={
                            "query": """
                            query($afterId: ID, $limit: Int!) {
                              moviesCursor(afterId: $afterId, limit: $limit) {
                                items {
                                  id
                                  title
                                  year
                                  runtime
                                  genres
                                  imdb { rating votes }
                                  released
                                }
                                nextCursor
                                hasMore
                              }
                            }
                            """,
                            "variables": {"afterId": after_id, "limit": 2500},
                        },
                    )
                    assert res.status_code == 200
                    payload = res.json()
                    assert "errors" not in payload, payload.get("errors")
                    batch = payload["data"]["moviesCursor"]
                    items = batch["items"]
                    if items and first_movie_id is None:
                        first_movie_id = items[0]["id"]
                    total_movies_seen += len(items)
                    if not batch["hasMore"]:
                        break
                    after_id = batch["nextCursor"]
                    assert after_id is not None

                assert total_movies_seen == movies_count

                # 3. Barrido completo de reviews crudas (Extended JSON) y filtradas (onlyRated=true)
                total_raw_reviews = 0
                after_id = None
                sample_raw_checked = False
                while True:
                    res = await client.post(
                        "/internal/graphql",
                        json={
                            "query": """
                            query($afterId: ID, $limit: Int!) {
                              rawReviewsBatch(afterId: $afterId, limit: $limit) {
                                items { id raw }
                                nextCursor
                                hasMore
                              }
                            }
                            """,
                            "variables": {"afterId": after_id, "limit": 5000},
                        },
                    )
                    assert res.status_code == 200
                    payload = res.json()
                    assert "errors" not in payload, payload.get("errors")
                    batch = payload["data"]["rawReviewsBatch"]
                    items = batch["items"]
                    if items and not sample_raw_checked:
                        raw_doc = items[0]["raw"]
                        assert "$oid" in raw_doc["_id"]
                        assert "$oid" in raw_doc["movie_id"]
                        sample_raw_checked = True
                    total_raw_reviews += len(items)
                    if not batch["hasMore"]:
                        break
                    after_id = batch["nextCursor"]

                assert total_raw_reviews == reviews_count

                rated_res = await client.post(
                    "/internal/graphql",
                    json={
                        "query": """
                        query {
                          reviewsCursor(limit: 500, onlyRated: true) {
                            items { id movieId userId rating date }
                            hasMore
                          }
                        }
                        """,
                    },
                )
                assert rated_res.status_code == 200
                rated_payload = rated_res.json()
                assert "errors" not in rated_payload, rated_payload.get("errors")
                rated_items = rated_payload["data"]["reviewsCursor"]["items"]
                assert len(rated_items) == 500
                assert all(1 <= item["rating"] <= 5 for item in rated_items)

                # 4. Búsqueda por título, género y query compuesta estilo interaction-service
                search_res = await client.post(
                    "/internal/graphql",
                    json={
                        "query": """
                        query($movieId: ID!) {
                          byTitle: movies(page: 1, limit: 12, q: "Matrix") {
                            items { id title year }
                            total
                          }
                          byGenre: movies(page: 1, limit: 12, genre: "Drama") {
                            items { id title genres }
                            total
                          }
                          systemState {
                            curation { status }
                            recommendations { status }
                          }
                          movie(id: $movieId) { id title }
                          invalidUser: user(id: "usr_0000") { id displayName }
                          emptyUser: user(id: "") { id displayName }
                          users(limit: 50) {
                            items { id displayName }
                            total
                          }
                        }
                        """,
                        "variables": {"movieId": first_movie_id},
                    },
                )
                assert search_res.status_code == 200
                s_payload = search_res.json()
                assert "errors" not in s_payload, s_payload.get("errors")
                data = s_payload["data"]
                assert data["byTitle"]["total"] >= 1
                assert data["byGenre"]["total"] >= 1
                assert data["movie"]["id"] == first_movie_id
                assert data["invalidUser"] is None
                assert data["emptyUser"] is None
                assert data["users"]["total"] == 2000
                assert len(data["users"]["items"]) == 50
                assert all(
                    u["id"] not in ("", "usr_0000") for u in data["users"]["items"]
                )
    finally:
        if not had_users_before:
            cleanup = DatabaseManager(settings)
            cleanup.connect()
            await cleanup.db.drop_collection("users")
            await cleanup.close()
