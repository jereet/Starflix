from pathlib import Path

from app.config import Settings
from app.engine.builder import build_recommendation_index
from app.engine.index import CatalogMovieInput, ReviewInput
from app.engine.storage import CATALOG_FILENAME, load_index_if_valid, save_index_atomic
from app.schemas import MovieImdb, MovieSummary


def _build_fixture_index():
    catalog = [
        CatalogMovieInput(
            summary=MovieSummary(
                id=f"{i:024x}",
                title=f"Movie {i}",
                year=2000 + i,
                genres=["Sci-Fi" if i % 2 == 0 else "Drama"],
                directors=[f"Director {i % 3}"],
                cast=[f"Actor {i}"],
                plot=f"Detailed synopsis about futuristic journey number {i}.",
                imdb=MovieImdb(rating=7.0 + (i % 3) * 0.5, votes=1000 * i),
            )
        )
        for i in range(1, 8)
    ]
    reviews = [
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0001", rating=5, comment="Great sci-fi plot!"),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0001", rating=4),
        ReviewInput(movie_id=f"{3:024x}", user_id="usr_0001", rating=5),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{4:024x}", user_id="usr_0002", rating=4),
        ReviewInput(movie_id=f"{6:024x}", user_id="usr_0002", rating=5),
    ]
    return build_recommendation_index(
        catalog,
        reviews,
        Settings(min_user_reviews_for_personalized=3),
        version="rec-test-v1",
        data_version="v1",
        indexed_at="2026-12-08T12:00:00Z",
    )


def test_save_and_load_roundtrip_preserves_exact_recommendations(tmp_path: Path) -> None:
    assert load_index_if_valid(tmp_path) is None

    original = _build_fixture_index()
    save_index_atomic(original, tmp_path)

    # No leftover .tmp files
    assert not list(tmp_path.glob("*.tmp"))

    loaded = load_index_if_valid(tmp_path)
    assert loaded is not None
    assert loaded.version == "rec-test-v1"
    assert loaded.data_version == "v1"
    assert loaded.indexed_at == "2026-12-08T12:00:00Z"
    assert loaded.movie_count == original.movie_count
    assert loaded.user_count == original.user_count

    assert loaded.recommend_for_user("usr_0001", limit=4) == original.recommend_for_user(
        "usr_0001", limit=4
    )
    assert loaded.recommend_for_user(None, limit=4) == original.recommend_for_user(
        None, limit=4
    )
    assert loaded.similar_for_movie(f"{2:024x}", limit=3) == original.similar_for_movie(
        f"{2:024x}", limit=3
    )


def test_corrupted_artifact_is_rejected_gracefully(tmp_path: Path) -> None:
    original = _build_fixture_index()
    save_index_atomic(original, tmp_path)

    # Tamper with catalog.json so SHA-256 mismatch is detected
    catalog_file = tmp_path / CATALOG_FILENAME
    catalog_file.write_text('{"movies":[],"userIds":[]}', encoding="utf-8")

    assert load_index_if_valid(tmp_path) is None
