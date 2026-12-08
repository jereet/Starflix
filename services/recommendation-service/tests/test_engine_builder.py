import pytest

from app.config import Settings
from app.engine.builder import build_recommendation_index, compute_bayesian_baseline
from app.engine.index import CatalogMovieInput, ReviewInput
from app.errors import ApiError, CODE_MOVIE_NOT_FOUND
from app.schemas import MovieImdb, MovieSummary


def _make_movie(
    idx: int,
    title: str,
    genres: list[str],
    directors: list[str],
    cast: list[str],
    plot: str,
    imdb_rating: float | None = 7.5,
    imdb_votes: int | None = 10000,
    year: int = 2010,
) -> CatalogMovieInput:
    oid = f"{idx:024x}"
    return CatalogMovieInput(
        summary=MovieSummary(
            id=oid,
            title=title,
            year=year,
            runtime=120,
            genres=genres,
            directors=directors,
            cast=cast,
            plot=plot,
            fullplot=plot,
            imdb=MovieImdb(rating=imdb_rating, votes=imdb_votes)
            if imdb_rating is not None
            else None,
        )
    )


def _sample_catalog() -> list[CatalogMovieInput]:
    return [
        _make_movie(
            1,
            "Galactic Heist",
            ["Sci-Fi", "Action"],
            ["Christopher Nolan"],
            ["Leonardo DiCaprio"],
            "Astronauts infiltrate a space station bending time and gravity.",
            imdb_rating=8.9,
            imdb_votes=850000,
            year=2014,
        ),
        _make_movie(
            2,
            "Quantum Dreamers",
            ["Sci-Fi", "Thriller"],
            ["Christopher Nolan"],
            ["Leonardo DiCaprio", "Cillian Murphy"],
            "Mind heist inside shared dreams and time dilation layers.",
            imdb_rating=8.8,
            imdb_votes=900000,
            year=2010,
        ),
        _make_movie(
            3,
            "Orbital Paradox",
            ["Sci-Fi", "Thriller"],
            ["Denis Villeneuve"],
            ["Amy Adams"],
            "Deep space paradox involving alien gravity waves and time travel.",
            imdb_rating=8.3,
            imdb_votes=400000,
            year=2016,
        ),
        _make_movie(
            4,
            "Pastry Romance",
            ["Romance", "Comedy"],
            ["Nancy Meyers"],
            ["Julia Roberts"],
            "Two bakers fall in love in a sunny Parisian patisserie.",
            imdb_rating=7.1,
            imdb_votes=60000,
            year=2008,
        ),
        _make_movie(
            5,
            "Wedding in Verona",
            ["Romance", "Comedy"],
            ["Nancy Meyers"],
            ["Julia Roberts"],
            "A cheerful romantic comedy about wedding letters in Italy.",
            imdb_rating=6.9,
            imdb_votes=45000,
            year=2010,
        ),
        _make_movie(
            6,
            "Love & Croissants",
            ["Romance", "Drama"],
            ["Richard Linklater"],
            ["Ethan Hawke"],
            "Romantic conversations walking through European cafes.",
            imdb_rating=8.0,
            imdb_votes=220000,
            year=2004,
        ),
        _make_movie(
            7,
            "Single Five Star Obscure",
            ["Documentary"],
            ["Unknown Director"],
            ["Unknown Actor"],
            "Short experimental clip.",
            imdb_rating=None,
            imdb_votes=None,
            year=2020,
        ),
    ]


def test_bayesian_baseline_prevents_single_vote_from_beating_acclaimed_hit() -> None:
    catalog = _sample_catalog()
    movies = [c.summary for c in catalog]
    import numpy as np

    # Movie 0 ("Galactic Heist", idx 0) has 40 votes averaging 4.8
    # Movie 6 ("Single Five Star Obscure", idx 6) has 1 vote of 5.0 and no IMDb
    counts = np.array([40, 25, 10, 5, 5, 12, 1], dtype=np.int32)
    sums = np.array([40 * 4.8, 25 * 4.7, 10 * 4.3, 5 * 3.5, 5 * 3.4, 12 * 4.2, 5.0])
    wr, wr_norm = compute_bayesian_baseline(movies, counts, sums)

    assert wr[0] > wr[6]
    assert 0.0 <= float(wr_norm.min()) <= float(wr_norm.max()) <= 1.0


def test_hybrid_engine_personalizes_excludes_rated_and_handles_cold_start() -> None:
    catalog = _sample_catalog()
    reviews = [
        # usr_0001 loves Sci-Fi (1, 2) and dislikes Romance (4)
        ReviewInput(
            movie_id=f"{1:024x}",
            user_id="usr_0001",
            rating=5,
            comment="Brilliant space station gravity and time travel thriller!",
        ),
        ReviewInput(
            movie_id=f"{2:024x}",
            user_id="usr_0001",
            rating=5,
            comment="Amazing quantum dreams and deep sci-fi atmosphere.",
        ),
        ReviewInput(
            movie_id=f"{4:024x}",
            user_id="usr_0001",
            rating=1,
            comment="Boring bakery romance.",
        ),
        # usr_0002 shares Sci-Fi taste with usr_0001 AND also rated movie 3 (Orbital Paradox) 5*
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{3:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{4:024x}", user_id="usr_0002", rating=1),
        # usr_0003 only has 1 review (< min_user_reviews_for_personalized=3) -> cold-start popular
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0003", rating=4),
        # Invalid/anomalous reviews ignored defensively
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0000", rating=5),
        ReviewInput(movie_id="ffffffffffffffffffffffff", user_id="usr_0001", rating=5),
    ]

    cfg = Settings(min_user_reviews_for_personalized=3, default_recommendations_limit=4)
    index = build_recommendation_index(catalog, reviews, cfg, data_version="curated-v1")

    # 1. Personalized recommendations for usr_0001
    res_u1 = index.recommend_for_user("usr_0001", limit=4)
    assert res_u1.strategy == "personalized"
    assert res_u1.userId == "usr_0001"
    returned_ids = {m.id for m in res_u1.items}
    # Must exclude movies 1, 2, 4 already rated by usr_0001
    assert f"{1:024x}" not in returned_ids
    assert f"{2:024x}" not in returned_ids
    assert f"{4:024x}" not in returned_ids
    # Top recommendation for Sci-Fi fan usr_0001 must be Movie 3 ("Orbital Paradox")
    assert res_u1.items[0].id == f"{3:024x}"

    # 2. Cold-start visitor without userId -> baseline popular
    res_anon = index.recommend_for_user(None, limit=4)
    assert res_anon.strategy == "popular"
    assert res_anon.userId is None
    assert len(res_anon.items) == 4
    assert res_anon.items[0].id in {f"{1:024x}", f"{2:024x}"}

    # 3. User with insufficient history (usr_0003 has 1 vote on movie 1) -> popular excluding movie 1
    res_u3 = index.recommend_for_user("usr_0003", limit=4)
    assert res_u3.strategy == "popular"
    assert res_u3.userId == "usr_0003"
    assert all(m.id != f"{1:024x}" for m in res_u3.items)

    # 4. Valid userId with 0 reviews in dataset (usr_1999) -> popular fallback
    res_u1999 = index.recommend_for_user("usr_1999", limit=4)
    assert res_u1999.strategy == "popular"
    assert res_u1999.userId == "usr_1999"
    assert len(res_u1999.items) == 4


def test_similar_movies_combines_content_and_corating_and_excludes_self() -> None:
    catalog = _sample_catalog()
    reviews = [
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0001", rating=5),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0001", rating=5),
        ReviewInput(movie_id=f"{1:024x}", user_id="usr_0002", rating=5),
        ReviewInput(movie_id=f"{2:024x}", user_id="usr_0002", rating=5),
    ]
    index = build_recommendation_index(catalog, reviews)

    sim = index.similar_for_movie(f"{1:024x}", limit=3)
    assert sim.movieId == f"{1:024x}"
    assert all(m.id != f"{1:024x}" for m in sim.items)
    # Quantum Dreamers (2) and Orbital Paradox (3) must rank ahead of Romance movies
    top2_ids = {m.id for m in sim.items[:2]}
    assert top2_ids == {f"{2:024x}", f"{3:024x}"}

    # Unknown movie id raises 404 MOVIE_NOT_FOUND
    with pytest.raises(ApiError) as exc_info:
        index.similar_for_movie("aaaaaaaaaaaaaaaaaaaaaaaa", limit=3)
    assert exc_info.value.status_code == 404
    assert exc_info.value.code == CODE_MOVIE_NOT_FOUND


def test_empty_catalog_builds_gracefully() -> None:
    index = build_recommendation_index([], [])
    assert index.movie_count == 0
    res = index.recommend_for_user("usr_0001", limit=5)
    assert res.items == []
    assert res.strategy == "popular"
