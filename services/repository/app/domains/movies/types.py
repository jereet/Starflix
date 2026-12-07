from enum import Enum

import strawberry


@strawberry.enum
class MovieSort(str, Enum):
    title_asc = "title_asc"
    year_desc = "year_desc"
    id_asc = "id_asc"


@strawberry.type
class MovieImdb:
    rating: float | None
    votes: int | None
    id: int | None


@strawberry.type
class MovieAwards:
    wins: int | None
    nominations: int | None
    text: str | None


@strawberry.type
class Movie:
    id: strawberry.ID
    title: str
    year: int | None
    runtime: int | None
    genres: list[str]
    directors: list[str]
    cast: list[str]
    writers: list[str]
    languages: list[str]
    countries: list[str]
    plot: str | None
    fullplot: str | None
    poster: str | None
    imdb: MovieImdb | None
    awards: MovieAwards | None
    metacritic: int | None
    rated: str | None
    released: str | None
    type: str | None


@strawberry.type
class MoviePage:
    items: list[Movie]
    page: int
    limit: int
    total: int
    total_pages: int
    has_next_page: bool
    has_prev_page: bool


@strawberry.type
class MovieCursorBatch:
    items: list[Movie]
    next_cursor: strawberry.ID | None
    has_more: bool


@strawberry.input
class MovieImdbPatchInput:
    rating: float | None = strawberry.UNSET
    votes: int | None = strawberry.UNSET


@strawberry.input
class MovieCurationPatchInput:
    id: strawberry.ID
    title: str | None = strawberry.UNSET
    year: int | None = strawberry.UNSET
    runtime: int | None = strawberry.UNSET
    genres: list[str] | None = strawberry.UNSET
    imdb: MovieImdbPatchInput | None = strawberry.UNSET
    unset_fields: list[str] | None = strawberry.UNSET


@strawberry.input
class QuarantineMovieInput:
    id: strawberry.ID
    reason: str
    canonical_movie_id: strawberry.ID | None = None
    run_id: str | None = None


@strawberry.type
class QuarantineResult:
    quarantined_count: int
    deleted_count: int
    missing_ids: list[strawberry.ID]
