import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import socket

from bson import ObjectId
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import uvicorn

from app.config import Settings
from app.db import DatabaseManager
from app.main import create_app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@asynccontextmanager
async def _running_repo_server(settings: Settings) -> AsyncIterator[str]:
    app = create_app(settings=settings)
    port = _find_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    base_url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(50):
            if server.started:
                break
            await asyncio.sleep(0.05)
        yield base_url
    finally:
        server.should_exit = True
        await task


async def test_mcp_protocol_tools_guardrails_and_coexistence(
    test_settings: Settings,
    test_db: DatabaseManager,
) -> None:
    m1 = ObjectId()
    m2 = ObjectId()
    m3 = ObjectId()
    orphan_movie_id = ObjectId()

    await test_db.movies.insert_many(
        [
            {
                "_id": m1,
                "title": "  Blade   Runner ",
                "year": "1982",
                "runtime": "117 min",
                "genres": "Sci-Fi, Thriller",
                "directors": ["Ridley Scott"],
                "plot": "Replicants in LA.",
                "imdb": {"rating": 8.1, "votes": 800000},
            },
            {
                "_id": m2,
                "title": "Blade Runner",
                "year": 1982,
                "runtime": 117,
                "genres": ["Sci-Fi", "Thriller"],
                "directors": ["Ridley Scott"],
                "plot": "Duplicate entry.",
                "imdb": {"rating": 8.1, "votes": 100},
            },
            {
                "_id": m3,
                "title": "Arrival",
                "year": 2016,
                "runtime": 116,
                "genres": ["Drama", "Sci-Fi"],
                "directors": ["Denis Villeneuve"],
                "plot": "Linguist communicates with aliens.",
                "imdb": {"rating": 7.9, "votes": 750000},
            },
        ]
    )

    r_unrated = ObjectId()
    r_unrateable = ObjectId()
    r_already_rated = ObjectId()
    r_spam_1 = ObjectId()
    r_spam_2 = ObjectId()
    r_spam_3 = ObjectId()
    r_user_empty = ObjectId()
    r_orphan = ObjectId()

    now = datetime(2025, 1, 10, 12, 0, 0, tzinfo=timezone.utc)
    await test_db.reviews.insert_many(
        [
            {
                "_id": r_unrated,
                "movie_id": m3,
                "user_id": "usr_0001",
                "user_name": "Alice",
                "user_email": "alice@example.com",
                "rating": None,
                "comment": "Deeply moving sci-fi masterpiece with brilliant pacing.",
                "date": now,
            },
            {
                "_id": r_unrateable,
                "movie_id": m3,
                "user_id": "usr_0002",
                "user_name": "Bob",
                "user_email": "bob@example.com",
                "rating": None,
                "comment": "Watched it on Tuesday.",
                "date": now,
            },
            {
                "_id": r_already_rated,
                "movie_id": m3,
                "user_id": "usr_0003",
                "user_name": "Carol",
                "user_email": "carol@example.com",
                "rating": 5,
                "comment": "Instant favorite.",
                "date": now,
            },
            {
                "_id": r_spam_1,
                "movie_id": m3,
                "user_id": "usr_0004",
                "user_name": "Dan",
                "user_email": "dan@example.com",
                "rating": 3,
                "comment": "placeholder_junk",
                "date": now,
            },
            {
                "_id": r_spam_2,
                "movie_id": m3,
                "user_id": "usr_0005",
                "user_name": "Eve",
                "user_email": "eve@example.com",
                "rating": 3,
                "comment": "placeholder_junk",
                "date": now,
            },
            {
                "_id": r_spam_3,
                "movie_id": m3,
                "user_id": "usr_0006",
                "user_name": "Frank",
                "user_email": "frank@example.com",
                "rating": 3,
                "comment": "placeholder_junk",
                "date": now,
            },
            {
                "_id": r_user_empty,
                "movie_id": m3,
                "user_id": "usr_0007",
                "user_name": "Grace",
                "user_email": "grace@example.com",
                "rating": 4,
                "comment": "",
                "date": now,
                "source": "user",
            },
            {
                "_id": r_orphan,
                "movie_id": orphan_movie_id,
                "user_id": "usr_0000",
                "user_name": "Bad",
                "user_email": "bad@example.com",
                "rating": 999,
                "comment": "???",
                "date": "yesterday",
            },
        ]
    )

    async with _running_repo_server(test_settings) as base_url:
        # 1. /health y /internal/graphql conviven sin conflictos
        async with httpx.AsyncClient(base_url=base_url) as http:
            health_res = await http.get("/health")
            assert health_res.status_code == 200
            assert health_res.json()["status"] == "ok"

            gql_res = await http.post(
                "/internal/graphql",
                json={"query": "{ systemState { curation { status } } }"},
            )
            assert gql_res.status_code == 200
            assert gql_res.json()["data"]["systemState"]["curation"]["status"] == "pending"

        # 2. Cliente MCP oficial conectado por Streamable HTTP a /internal/mcp
        mcp_url = f"{base_url}/internal/mcp"
        async with streamable_http_client(mcp_url) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_result = await session.list_tools()
                tool_names = {t.name for t in tools_result.tools}
                assert tool_names == {
                    "get_curation_snapshot",
                    "discover_anomalous_values",
                    "get_anomalous_movies_batch",
                    "get_suspicious_reviews_batch",
                    "get_unrated_reviews_batch",
                    "search_catalog_movies",
                    "apply_review_inferences",
                    "apply_movie_curation_decisions",
                }

                # 2a. Snapshot inicial
                snap_res = await session.call_tool("get_curation_snapshot", {})
                assert not snap_res.isError
                snap = snap_res.structuredContent
                assert snap["movies_total"] == 3
                assert snap["reviews_total"] == 8
                assert snap["movies"]["title_whitespace"] == 1
                assert snap["movies"]["invalid_year"] == 1
                assert snap["movies"]["invalid_runtime"] == 1
                assert snap["movies"]["invalid_genres"] == 1
                assert snap["reviews"]["orphan_reviews"] == 1
                assert snap["reviews"]["invalid_user_reviews"] == 1
                assert snap["reviews"]["unrated_reviews"] == 2

                # 2b. Descubrimiento agrupado sin listas negras
                disc_res = await session.call_tool(
                    "discover_anomalous_values",
                    {"target": "review_suspicious_comment", "limit": 10},
                )
                assert not disc_res.isError
                groups = disc_res.structuredContent["groups"]
                repeated = next(
                    (g for g in groups if g["raw_value"] == "placeholder_junk"), None
                )
                assert repeated is not None
                assert repeated["count"] == 3

                # 2c. Búsqueda compacta en catálogo
                search_res = await session.call_tool(
                    "search_catalog_movies",
                    {"query": "Arrival", "limit": 5},
                )
                assert not search_res.isError
                assert len(search_res.structuredContent["items"]) == 1
                assert search_res.structuredContent["items"][0]["id"] == str(m3)

                # 2d. Lote de reseñas unrated enriquecidas con movie_title
                unrated_res = await session.call_tool(
                    "get_unrated_reviews_batch",
                    {"limit": 10},
                )
                assert not unrated_res.isError
                unrated_items = unrated_res.structuredContent["items"]
                assert len(unrated_items) == 2
                assert all(item["movie_title"] == "Arrival" for item in unrated_items)

                # 2e. Aplicar inferencias + guardrails + remove + purge agrupado
                inf_res = await session.call_tool(
                    "apply_review_inferences",
                    {
                        "run_id": "run_mcp_test",
                        "model": "gemma-4-26b-a4b-it",
                        "decisions": [
                            {
                                "review_id": str(r_unrated),
                                "action": "infer_rating",
                                "rating": 5,
                                "justification": "Strong praise for sci-fi masterpiece.",
                                "confidence": 0.94,
                            },
                            {
                                "review_id": str(r_unrateable),
                                "action": "infer_rating",
                                "rating": 9,  # inválido -> rechazado parcialmente
                                "justification": "Invalid rating test.",
                            },
                            {
                                "review_id": str(r_already_rated),
                                "action": "infer_rating",
                                "rating": 2,  # ya tenía rating -> guardrail
                                "justification": "Should not overwrite existing rating.",
                            },
                        ],
                        "purge_exact_comments": [
                            {
                                "raw_comment": "placeholder_junk",
                                "reason": "Repeated filler comment.",
                            }
                        ],
                    },
                )
                assert not inf_res.isError
                inf_out = inf_res.structuredContent
                assert inf_out["inferred_count"] == 1
                assert inf_out["purged_by_comment_count"] == 3
                rejected_map = {r["item_id"]: r["reason"] for r in inf_out["rejected"]}
                assert rejected_map[str(r_unrateable)] == "invalid_rating_range"
                assert rejected_map[str(r_already_rated)] == "already_rated"

                # Eliminar la reseña no calificable explícitamente
                rem_res = await session.call_tool(
                    "apply_review_inferences",
                    {
                        "run_id": "run_mcp_test",
                        "model": "gemma-4-26b-a4b-it",
                        "decisions": [
                            {
                                "review_id": str(r_unrateable),
                                "action": "remove_review",
                                "anomaly_type": "llm_rating_inference",
                                "justification": "Neutral factual note without rating sentiment.",
                            }
                        ],
                    },
                )
                assert not rem_res.isError
                assert rem_res.structuredContent["removed_count"] == 1

                # 2f. Curación de películas y cuarentena vía MCP
                mov_res = await session.call_tool(
                    "apply_movie_curation_decisions",
                    {
                        "run_id": "run_mcp_test",
                        "model": "gemma-4-26b-a4b-it",
                        "fixes": [
                            {
                                "movie_id": str(m1),
                                "field": "title",
                                "new_value": "Blade Runner",
                                "reason": "Normalize spacing",
                            },
                            {
                                "movie_id": str(m1),
                                "field": "year",
                                "new_value": 1982,
                                "reason": "Convert string year to int",
                            },
                            {
                                "movie_id": str(m1),
                                "field": "runtime",
                                "new_value": 117,
                                "reason": "Parse runtime minutes",
                            },
                            {
                                "movie_id": str(m1),
                                "field": "genres",
                                "new_value": ["Sci-Fi", "Thriller"],
                                "reason": "Split genres string",
                            },
                            {
                                "movie_id": str(m1),
                                "field": "year",
                                "new_value": 1800,  # fuera de rango -> rejected
                                "reason": "Invalid year check",
                            },
                        ],
                        "quarantine": [
                            {
                                "duplicate_movie_id": str(m2),
                                "canonical_movie_id": str(m1),
                                "reason": "Duplicate Blade Runner (1982)",
                            }
                        ],
                    },
                )
                assert not mov_res.isError
                mov_out = mov_res.structuredContent
                assert mov_out["applied_fixes"] == 4
                assert mov_out["quarantined_movies"] == 1
                assert len(mov_out["rejected"]) == 1

    # 3. Verificación directa en MongoDB
    updated_unrated = await test_db.reviews.find_one({"_id": r_unrated})
    assert updated_unrated is not None
    assert updated_unrated["rating"] == 5

    preserved_rated = await test_db.reviews.find_one({"_id": r_already_rated})
    assert preserved_rated is not None
    assert preserved_rated["rating"] == 5

    assert await test_db.reviews.find_one({"_id": r_unrateable}) is None
    assert await test_db.reviews.find_one({"_id": r_spam_1}) is None
    assert await test_db.reviews.find_one({"_id": r_user_empty}) is not None

    canonical_m1 = await test_db.movies.find_one({"_id": m1})
    assert canonical_m1 is not None
    assert canonical_m1["title"] == "Blade Runner"
    assert canonical_m1["year"] == 1982
    assert await test_db.movies.find_one({"_id": m2}) is None
    assert await test_db.movies_quarantine.find_one({"_id": m2}) is not None

    inferred_log = await test_db.audit_logs.find_one({"documentId": str(r_unrated)})
    assert inferred_log is not None
    assert inferred_log["status"] == "inferred"
    assert inferred_log["llm"]["sourceComment"] == "Deeply moving sci-fi masterpiece with brilliant pacing."
