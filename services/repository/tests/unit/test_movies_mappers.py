from copy import deepcopy
from datetime import datetime, timezone

from bson import ObjectId

from app.domains.movies.mappers import MOVIE_FIELD_MAP, map_movie, parse_genres_value


def test_map_movie_valid_complete_document_and_non_mutation() -> None:
    oid = ObjectId()
    released_dt = datetime(1999, 3, 31, 0, 0, 0, tzinfo=timezone.utc)
    raw = {
        "_id": oid,
        "title": "The Matrix",
        "year": 1999,
        "runtime": 136,
        "genres": ["Action", "Sci-Fi"],
        "directors": ["Lana Wachowski", "Lilly Wachowski"],
        "cast": ["Keanu Reeves", "Laurence Fishburne"],
        "writers": ["Lilly Wachowski", "Lana Wachowski"],
        "languages": ["English"],
        "countries": ["USA", "Australia"],
        "plot": "A computer hacker learns about the true nature of reality.",
        "fullplot": "Extended plot.",
        "poster": "https://example.com/matrix.jpg",
        "imdb": {"rating": 8.7, "votes": 1900000, "id": 133093},
        "awards": {"wins": 42, "nominations": 51, "text": "Won 4 Oscars."},
        "metacritic": 73,
        "rated": "R",
        "released": released_dt,
        "type": "movie",
    }
    snapshot = deepcopy(raw)

    movie = map_movie(raw)

    assert raw == snapshot
    assert str(movie.id) == str(oid)
    assert movie.title == "The Matrix"
    assert movie.year == 1999
    assert movie.runtime == 136
    assert movie.genres == ["Action", "Sci-Fi"]
    assert movie.directors == ["Lana Wachowski", "Lilly Wachowski"]
    assert movie.cast == ["Keanu Reeves", "Laurence Fishburne"]
    assert movie.writers == ["Lilly Wachowski", "Lana Wachowski"]
    assert movie.languages == ["English"]
    assert movie.countries == ["USA", "Australia"]
    assert movie.plot == "A computer hacker learns about the true nature of reality."
    assert movie.fullplot == "Extended plot."
    assert movie.poster == "https://example.com/matrix.jpg"
    assert movie.imdb is not None
    assert movie.imdb.rating == 8.7
    assert movie.imdb.votes == 1900000
    assert movie.imdb.id == 133093
    assert movie.awards is not None
    assert movie.awards.wins == 42
    assert movie.awards.nominations == 51
    assert movie.awards.text == "Won 4 Oscars."
    assert movie.metacritic == 73
    assert movie.rated == "R"
    assert movie.released == "1999-03-31T00:00:00Z"
    assert movie.type == "movie"


def test_map_movie_year_anomalies(monkeypatch) -> None:
    # El máximo es el año en curso: se fija para no depender de la fecha real.
    monkeypatch.setattr("app.domains.movies.mappers.current_utc_year", lambda: 2026)
    base_id = ObjectId()
    cases = [
        (-2015, None),
        (1887, None),
        (2027, None),
        (1888, 1888),
        (2026, 2026),
        ("1994", 1994),
        (" 2001 ", 2001),
        ("2015è", None),
        ("circa 1999", None),
        ("2006è2007", None),
        (None, None),
        (True, None),
        (False, None),
        (1994.0, None),
    ]
    for raw_year, expected in cases:
        movie = map_movie({"_id": base_id, "title": "Test", "year": raw_year})
        assert movie.year == expected


def test_map_movie_runtime_anomalies() -> None:
    base_id = ObjectId()
    cases = [
        (-180, None),
        (0, None),
        (601, None),
        (1256, None),
        (1, 1),
        (600, 600),
        ("120", 120),
        (" 95 ", 95),
        ("120 min", None),
        ("2h 4m", None),
        (None, None),
        (True, None),
        (False, None),
    ]
    for raw_runtime, expected in cases:
        movie = map_movie({"_id": base_id, "title": "Test", "runtime": raw_runtime})
        assert movie.runtime == expected


def test_map_movie_genres_anomalies() -> None:
    base_id = ObjectId()
    assert map_movie({"_id": base_id, "title": "T", "genres": [" Drama ", "", "Action", "Drama"]}).genres == [
        "Drama",
        "Action",
    ]
    assert map_movie({"_id": base_id, "title": "T", "genres": "Action, Drama"}).genres == [
        "Action",
        "Drama",
    ]
    assert map_movie({"_id": base_id, "title": "T", "genres": "Drama / Thriller"}).genres == [
        "Drama",
        "Thriller",
    ]
    assert map_movie({"_id": base_id, "title": "T", "genres": "Comedy|Drama"}).genres == [
        "Comedy",
        "Drama",
    ]
    assert map_movie({"_id": base_id, "title": "T", "genres": None}).genres == []
    assert map_movie({"_id": base_id, "title": "T"}).genres == []
    assert parse_genres_value("Action, , Action / Comedy") == ["Action", "Comedy"]


def test_map_movie_imdb_anomalies() -> None:
    base_id = ObjectId()

    movie = map_movie(
        {
            "_id": base_id,
            "title": "Test",
            "imdb": {"rating": "7.2", "votes": "1,208", "id": 42},
        }
    )
    assert movie.imdb is not None
    assert movie.imdb.rating == 7.2
    assert movie.imdb.votes == 1208
    assert movie.imdb.id == 42

    for bad_rating in (60, -1, 14.5, "", "abc", float("nan"), True, None):
        m = map_movie({"_id": base_id, "title": "Test", "imdb": {"rating": bad_rating, "votes": ""}})
        assert m.imdb is not None
        assert m.imdb.rating is None
        assert m.imdb.votes is None

    for bad_votes in (-5, "", "1,2", "abc", True, None):
        m = map_movie({"_id": base_id, "title": "Test", "imdb": {"rating": 0, "votes": bad_votes}})
        assert m.imdb is not None
        assert m.imdb.rating == 0.0
        assert m.imdb.votes is None

    assert map_movie({"_id": base_id, "title": "Test", "imdb": None}).imdb is None


def test_map_movie_released_and_minimal_projection_defaults() -> None:
    base_id = ObjectId()

    naive_dt = datetime(2020, 5, 1, 12, 30, 0)
    m_naive = map_movie({"_id": base_id, "title": "Naive", "released": naive_dt})
    assert m_naive.released == "2020-05-01T12:30:00Z"

    m_str = map_movie({"_id": base_id, "title": "Str", "released": " 2020-05-01 "})
    assert m_str.released == "2020-05-01"

    m_empty = map_movie({"_id": base_id})
    assert m_empty.title == ""
    assert m_empty.genres == []
    assert m_empty.directors == []
    assert m_empty.cast == []
    assert m_empty.writers == []
    assert m_empty.languages == []
    assert m_empty.countries == []
    assert m_empty.released is None
    assert m_empty.metacritic is None
    assert "id" in MOVIE_FIELD_MAP and MOVIE_FIELD_MAP["id"] == ["_id"]
