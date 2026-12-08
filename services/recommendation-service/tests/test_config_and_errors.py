import pytest
from pydantic import ValidationError

from app.config import Settings
from app.errors import (
    CODE_BAD_USER_INPUT,
    CODE_MOVIE_NOT_FOUND,
    CODE_RECOMMENDATIONS_INDEXING,
    ApiError,
    format_error_body,
    movie_not_found,
    recommendations_locked,
    validate_limit,
    validate_object_id,
    validate_optional_user_id,
)
from app.schemas import MovieImdb, MovieSummary, RecommendationsResponse, SimilarMoviesResponse


def test_default_settings_align_with_gateway_and_repository() -> None:
    cfg = Settings()
    assert cfg.port == 3002
    assert cfg.repository_url == "http://repository:8000"
    assert cfg.rabbitmq_exchange == "starflix.events"
    assert cfg.default_recommendations_limit == 12
    assert cfg.default_similar_limit == 10
    assert cfg.repository_movies_batch_size <= 5000
    assert cfg.repository_reviews_batch_size <= 5000


def test_settings_rejects_invalid_repository_url() -> None:
    with pytest.raises(ValidationError):
        Settings(repository_url="mongodb://mongodb:27017")


def test_validate_optional_user_id_accepts_valid_range_and_none() -> None:
    assert validate_optional_user_id(None) is None
    assert validate_optional_user_id("usr_0001") == "usr_0001"
    assert validate_optional_user_id("  usr_2000 ") == "usr_2000"


@pytest.mark.parametrize(
    "bad_user",
    ["", "   ", "usr_0000", "usr_2001", "usr_42", "admin", "USR_0001"],
)
def test_validate_optional_user_id_rejects_out_of_range(bad_user: str) -> None:
    with pytest.raises(ApiError) as exc_info:
        validate_optional_user_id(bad_user)
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == CODE_BAD_USER_INPUT


def test_validate_object_id_normalizes_and_rejects_invalid() -> None:
    assert validate_object_id("573A13A4F29313CAABD10527") == "573a13a4f29313caabd10527"
    with pytest.raises(ApiError) as exc_info:
        validate_object_id("no-es-object-id")
    assert exc_info.value.status_code == 400
    assert exc_info.value.code == CODE_BAD_USER_INPUT


def test_validate_limit_bounds() -> None:
    assert validate_limit(None, 12, 50) == 12
    assert validate_limit(20, 12, 50) == 20
    for invalid in (0, -3, 51):
        with pytest.raises(ApiError) as exc_info:
            validate_limit(invalid, 12, 50)
        assert exc_info.value.status_code == 400


def test_error_envelopes_match_gateway_contract() -> None:
    locked = recommendations_locked()
    assert locked.status_code == 423
    assert locked.code == CODE_RECOMMENDATIONS_INDEXING
    assert locked.headers == {"Retry-After": "10"}
    assert format_error_body(locked.code, locked.message) == {
        "error": {
            "code": "RECOMMENDATIONS_INDEXING",
            "message": "El motor de recomendaciones aún se está inicializando.",
        }
    }

    not_found = movie_not_found("573a13a4f29313caabd10527")
    assert not_found.status_code == 404
    assert not_found.code == CODE_MOVIE_NOT_FOUND
    assert not_found.headers == {}


def test_schemas_serialize_exact_camel_case_keys() -> None:
    movie = MovieSummary(
        id="573a13a4f29313caabd10527",
        title="Blade Runner",
        year=1982,
        runtime=117,
        genres=["Sci-Fi", "Thriller"],
        directors=["Ridley Scott"],
        cast=["Harrison Ford"],
        imdb=MovieImdb(rating=8.1, votes=412000),
        rated="R",
    )
    rec_resp = RecommendationsResponse(items=[movie], strategy="personalized", userId="usr_0001")
    dumped = rec_resp.model_dump()
    assert set(dumped.keys()) == {"items", "strategy", "userId"}
    assert dumped["userId"] == "usr_0001"

    sim_resp = SimilarMoviesResponse(items=[movie], movieId=movie.id)
    assert set(sim_resp.model_dump().keys()) == {"items", "movieId"}
