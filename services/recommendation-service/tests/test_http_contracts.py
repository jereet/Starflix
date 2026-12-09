import asyncio
import gzip
import json
from pathlib import Path
import time

import httpx

from app.config import Settings
from app.engine.builder import build_recommendation_index
from app.engine.index import CatalogMovieInput, ReviewInput
from app.main import create_app
from app.schemas import MovieImdb, MovieSummary
from tests.doubles import MockMessagingBus, MockRepositoryClient


def _fixture_data() -> tuple[list[CatalogMovieInput], list[ReviewInput]]:
    movies = [
        CatalogMovieInput(
            summary=MovieSummary(
                id=f"{i:024x}",
                title=f"Star Horizon {i}" if i <= 2 else f"Cinema Title {i}",
                year=1995 + i,
                runtime=110 + i,
                genres=["Sci-Fi", "Thriller"] if i <= 5 else ["Comedy", "Romance"],
                directors=[f"Director {i % 4}"],
                cast=[f"Actor {i % 5}", f"CoStar {i}"],
                plot=f"Deep space exploration mission {i} with time dilation."
                if i <= 5
                else f"Lighthearted romantic comedy in Europe {i}.",
                imdb=MovieImdb(rating=7.2 + (i % 3) * 0.6, votes=5000 * i),
            )
        )
        for i in range(1, 12)
    ]
    reviews = [
        ReviewInput(
            movie_id=f"{1:024x}",
            user_id="usr_0001",
            rating=5,
            comment="Incredible space mission and time dilation story!",
        ),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0001", rating=5),
        ReviewInput(movie_id=f"{3:024x}", user_id="usr_0001", rating=4),
        ReviewInput(movie_id=f"{8:024x}", user_id="usr_0001", rating=1),
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0002", rating=4),
        ReviewInput(movie_id=f"{4:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{5:024x}", user_id="usr_0002", rating=5),
    ]
    return movies, reviews


async def test_cold_start_423_then_unlocks_on_catalog_cleaned_and_warm_starts(
    tmp_path: Path,
) -> None:
    movies, reviews = _fixture_data()
    repo = MockRepositoryClient(movies=movies, reviews=reviews, curation_status="running")
    bus = MockMessagingBus()
    cfg = Settings(
        data_dir=tmp_path,
        default_recommendations_limit=4,
        default_similar_limit=3,
    )
    app = create_app(settings=cfg, repository_client=repo, messaging_bus=bus)

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            # 1. Health is 200 with indexStatus == "pending" during cold-start curation
            health_res = await client.get("/health", headers={"X-Request-Id": "req-health-1"})
            assert health_res.status_code == 200
            assert health_res.headers["X-Request-Id"] == "req-health-1"
            assert health_res.json()["indexStatus"] == "pending"

            # 2. Internal routes return 423 RECOMMENDATIONS_INDEXING before catalog.cleaned
            #    with `Retry-After: 10` so clients know when to retry.
            locked_rec = await client.get("/internal/recommendations?userId=usr_0001")
            assert locked_rec.status_code == 423
            assert locked_rec.json()["error"]["code"] == "RECOMMENDATIONS_INDEXING"
            assert locked_rec.headers["Retry-After"] == "10"

            locked_sim = await client.get(f"/internal/movies/{1:024x}/similar")
            assert locked_sim.status_code == 423
            assert locked_sim.json()["error"]["code"] == "RECOMMENDATIONS_INDEXING"
            assert locked_sim.headers["Retry-After"] == "10"

            # 3. Degraded curation event MUST NOT unlock recommendations
            await bus.emit_raw_catalog_cleaned(
                json.dumps(
                    {
                        "version": 1,
                        "type": "catalog.cleaned",
                        "occurredAt": "2026-12-08T12:00:00Z",
                        "payload": {"status": "degraded", "dataVersion": "v-deg"},
                    }
                ).encode("utf-8"),
                message_id="msg-deg",
            )
            assert (await client.get("/internal/recommendations")).status_code == 423
            assert len(bus.published_ready) == 0

            # 4. Valid catalog.cleaned triggers indexing, disk persistence and recommendations.ready
            await bus.emit_raw_catalog_cleaned(
                json.dumps(
                    {
                        "version": 1,
                        "type": "catalog.cleaned",
                        "occurredAt": "2026-12-08T12:01:00Z",
                        "payload": {"status": "done", "dataVersion": "v1"},
                    }
                ).encode("utf-8"),
                message_id="msg-done-1",
            )
            assert len(bus.published_ready) == 1
            ready_envelope = json.loads(bus.published_ready[0][1].decode("utf-8"))
            assert ready_envelope["type"] == "recommendations.ready"
            assert ready_envelope["payload"]["dataVersion"] == "v1"
            assert bus.published_ready[0][0].startswith("rec-ready-")

            # 4b. Same data_version again (republished catalog.cleaned): no rebuild, no republish
            movies_calls_before = repo.fetch_movies_calls
            await bus.emit_raw_catalog_cleaned(
                json.dumps(
                    {
                        "version": 1,
                        "type": "catalog.cleaned",
                        "occurredAt": "2026-12-08T12:02:00Z",
                        "payload": {"status": "done", "dataVersion": "v1"},
                    }
                ).encode("utf-8"),
                message_id="msg-done-1-bis",
            )
            assert len(bus.published_ready) == 1
            assert repo.fetch_movies_calls == movies_calls_before

            health_ready = await client.get("/health")
            assert health_ready.json()["indexStatus"] == "ready"
            assert health_ready.json()["dataVersion"] == "v1"

            # 5. Personalized recommendations exclude rated movies (1, 2, 3, 8)
            rec_u1 = await client.get("/internal/recommendations?userId=usr_0001")
            assert rec_u1.status_code == 200
            body_u1 = rec_u1.json()
            assert body_u1["strategy"] == "personalized"
            assert body_u1["userId"] == "usr_0001"
            assert len(body_u1["items"]) == 4
            u1_ids = {m["id"] for m in body_u1["items"]}
            assert u1_ids.isdisjoint({f"{1:024x}", f"{2:024x}", f"{3:024x}", f"{8:024x}"})

            # 6. Anonymous request returns baseline popular
            rec_pop = await client.get("/internal/recommendations")
            assert rec_pop.status_code == 200
            assert rec_pop.json()["strategy"] == "popular"
            assert rec_pop.json()["userId"] is None

            # 7. Similar movies exclude queried movie; non-existent returns 404
            sim_ok = await client.get(f"/internal/movies/{1:024x}/similar")
            assert sim_ok.status_code == 200
            assert sim_ok.json()["movieId"] == f"{1:024x}"
            assert all(m["id"] != f"{1:024x}" for m in sim_ok.json()["items"])

            sim_404 = await client.get(f"/internal/movies/{999:024x}/similar")
            assert sim_404.status_code == 404
            assert sim_404.json()["error"]["code"] == "MOVIE_NOT_FOUND"

            # 8. Input validation errors return 400 BAD_USER_INPUT
            bad_user = await client.get("/internal/recommendations?userId=usr_0000")
            assert bad_user.status_code == 400
            assert bad_user.json()["error"]["code"] == "BAD_USER_INPUT"

            bad_oid = await client.get("/internal/movies/not-an-objectid/similar")
            assert bad_oid.status_code == 400
            assert bad_oid.json()["error"]["code"] == "BAD_USER_INPUT"

            unknown_route = await client.get("/internal/unknown")
            assert unknown_route.status_code == 404
            assert unknown_route.json()["error"]["code"] == "ROUTE_NOT_FOUND"

    # 9. WARM START: new app instance over same tmp_path loads immediately without hitting Repository
    warm_repo = MockRepositoryClient(movies=[], reviews=[], curation_status="done")
    warm_bus = MockMessagingBus()
    warm_app = create_app(settings=cfg, repository_client=warm_repo, messaging_bus=warm_bus)

    async with warm_app.router.lifespan_context(warm_app):
        transport = httpx.ASGITransport(app=warm_app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            res_warm = await client.get("/internal/recommendations?userId=usr_0001")
            assert res_warm.status_code == 200
            assert res_warm.json()["strategy"] == "personalized"
            assert warm_repo.fetch_movies_calls == 0
            assert warm_repo.fetch_reviews_calls == 0
            # Warm start loads previous artifacts without publishing recommendations.ready
            assert len(warm_bus.published_ready) == 0
            assert "Retry-After" not in res_warm.headers


async def test_auto_recovery_indexes_automatically_when_curation_already_done(
    tmp_path: Path,
) -> None:
    movies, reviews = _fixture_data()
    repo = MockRepositoryClient(
        movies=movies, reviews=reviews, curation_status="done", data_version="v-recovered"
    )
    bus = MockMessagingBus()
    cfg = Settings(data_dir=tmp_path)
    app = create_app(settings=cfg, repository_client=repo, messaging_bus=bus)

    async with app.router.lifespan_context(app):
        # Allow background auto-recovery task to complete
        for _ in range(40):
            if app.state.coordinator.index_status == "ready":
                break
            await asyncio.sleep(0.05)

        assert app.state.coordinator.index_status == "ready"
        assert len(bus.published_ready) == 1
        envelope = json.loads(bus.published_ready[0][1].decode("utf-8"))
        assert envelope["payload"]["dataVersion"] == "v-recovered"


def test_real_dataset_cpu_build_and_sub_100ms_p95_latency_benchmark() -> None:
    """
    Prueba de humo y latencia sobre el dataset semilla real (~19.8k películas y ~61.5k reseñas):
    verifica que el entrenamiento completo en CPU y el percentil 95 de consulta cumplan
    holgadamente la restricción < 100 ms del enunciado.
    """
    repo_root = Path(__file__).resolve().parents[3]
    movies_gz = repo_root / "dataset" / "movies.json.gz"
    reviews_gz = repo_root / "dataset" / "reviews.json.gz"
    if not (movies_gz.is_file() and reviews_gz.is_file()):
        return

    catalog: list[CatalogMovieInput] = []
    with gzip.open(movies_gz, "rt", encoding="utf-8") as fh:
        for line in fh:
            doc = json.loads(line)
            oid = doc["_id"]["$oid"]
            raw_genres = doc.get("genres") or []
            if isinstance(raw_genres, str):
                genres = [
                    g.strip()
                    for g in raw_genres.replace("/", ",").replace("|", ",").split(",")
                    if g.strip()
                ]
            else:
                genres = [str(g) for g in raw_genres]

            raw_year = doc.get("year")
            year = raw_year if isinstance(raw_year, int) and 1888 <= raw_year <= 2026 else None

            raw_imdb = doc.get("imdb") or {}
            ir = raw_imdb.get("rating")
            iv = raw_imdb.get("votes")
            imdb_rating = float(ir) if isinstance(ir, (int, float)) and 0 < ir <= 10 else None
            imdb_votes = int(iv) if isinstance(iv, int) and iv >= 0 else None

            catalog.append(
                CatalogMovieInput(
                    summary=MovieSummary(
                        id=oid,
                        title=str(doc.get("title") or "").strip(),
                        year=year,
                        genres=genres,
                        directors=[str(d) for d in (doc.get("directors") or [])],
                        cast=[str(c) for c in (doc.get("cast") or [])],
                        plot=doc.get("plot"),
                        fullplot=doc.get("fullplot"),
                        poster=doc.get("poster"),
                        imdb=MovieImdb(rating=imdb_rating, votes=imdb_votes)
                        if imdb_rating is not None
                        else None,
                    ),
                    writers=tuple(str(w) for w in (doc.get("writers") or [])),
                )
            )

    reviews: list[ReviewInput] = []
    with gzip.open(reviews_gz, "rt", encoding="utf-8") as fh:
        for line in fh:
            doc = json.loads(line)
            r = doc.get("rating")
            try:
                ri = int(r) if r is not None else 0
            except (ValueError, TypeError):
                ri = 0
            if 1 <= ri <= 5:
                reviews.append(
                    ReviewInput(
                        movie_id=doc["movie_id"]["$oid"],
                        user_id=str(doc.get("user_id") or ""),
                        rating=ri,
                        comment=str(doc.get("comment") or ""),
                    )
                )

    t0 = time.perf_counter()
    index = build_recommendation_index(catalog, reviews)
    build_seconds = time.perf_counter() - t0

    # Debe entrenar holgadamente en CPU (< 120s incluso en CPUs lentas; típicamente < 15s)
    assert build_seconds < 120.0
    assert index.movie_count > 19000
    assert index.user_count == 2000

    # Medir p95 sobre 200 consultas reales (100 personalizadas + 100 similares)
    latencies_ms: list[float] = []
    sample_movies = [index.movies[i * 150].id for i in range(100)]
    for i in range(1, 101):
        uid = f"usr_{i:04d}"
        q0 = time.perf_counter()
        res = index.recommend_for_user(uid, limit=12)
        latencies_ms.append((time.perf_counter() - q0) * 1000.0)
        assert len(res.items) == 12
        assert res.strategy == "personalized"

    for mid in sample_movies:
        q0 = time.perf_counter()
        sres = index.similar_for_movie(mid, limit=10)
        latencies_ms.append((time.perf_counter() - q0) * 1000.0)
        assert len(sres.items) == 10

    latencies_ms.sort()
    p95_ms = latencies_ms[int(0.95 * len(latencies_ms))]
    assert p95_ms < 100.0
