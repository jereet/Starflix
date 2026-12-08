import os

import pytest

from app.config import Settings
from app.db import DatabaseManager
from app.mcp.context import MCPContext
from app.mcp.tools import diagnostics, movies_curation, reviews_curation


def _real_settings() -> Settings:
    return Settings(
        mongo_uri=os.getenv("MONGO_URI", "mongodb://mongodb:27017"),
        mongo_db=os.getenv("MONGO_DB", "peliculas-proyectos"),
        server_selection_timeout_ms=3000,
    )


async def test_mcp_diagnostics_on_real_seed_dataset() -> None:
    settings = _real_settings()
    manager = DatabaseManager(settings)
    manager.connect()
    if not await manager.ping():
        await manager.close()
        pytest.skip("MongoDB real no disponible")

    try:
        movies_count = await manager.movies.count_documents({})
        reviews_count = await manager.reviews.count_documents({})
        if movies_count < 19000 or reviews_count < 61000:
            pytest.skip("El dataset semilla completo no está cargado en MongoDB")

        ctx = MCPContext(db=manager, settings=settings)

        # 1. Snapshot completo del dataset semilla crudo
        snap = await diagnostics.get_curation_snapshot(ctx)
        assert snap.movies_total == 19842
        assert snap.reviews_total == 61488
        assert snap.movies.invalid_year > 0
        assert snap.movies.invalid_runtime > 0
        assert snap.movies.invalid_genres > 0
        assert snap.movies.duplicate_groups > 0
        assert snap.reviews.orphan_reviews == 350
        assert snap.reviews.invalid_user_reviews == 459
        assert snap.reviews.duplicate_vote_groups == 458
        assert snap.reviews.unrated_reviews == 928
        assert snap.reviews.suspicious_comments > 0

        # 2. Descubrimiento agnóstico de comentarios sospechosos repetidos/vacíos
        discovered = await diagnostics.discover_anomalous_values(
            ctx, target="review_suspicious_comment", limit=25
        )
        assert len(discovered.groups) > 0
        found_values = {str(g.raw_value).strip().lower() for g in discovered.groups}
        assert "" in found_values or "..." in found_values or "none" in found_values

        # 3. Lote de reseñas unrated enriquecido con movie_title
        unrated = await reviews_curation.get_unrated_reviews_batch(ctx, limit=25)
        assert len(unrated.items) == 25
        assert unrated.has_more is True
        assert unrated.next_cursor is not None
        assert all(item.comment.strip() != "" for item in unrated.items)
        assert any(item.movie_title is not None for item in unrated.items)

        # 4. Lote de películas con violaciones y grupos duplicados
        bad_movies = await movies_curation.get_anomalous_movies_batch(
            ctx, focus="field_violations", limit=25
        )
        assert len(bad_movies.items) == 25
        assert all(len(m.violations) > 0 for m in bad_movies.items)

        dup_movies = await movies_curation.get_anomalous_movies_batch(
            ctx, focus="duplicate_groups", limit=10
        )
        assert len(dup_movies.duplicate_groups) == 10
        assert all(len(g.candidates) >= 2 for g in dup_movies.duplicate_groups)
    finally:
        await manager.close()
