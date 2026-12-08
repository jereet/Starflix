"""Modelos Pydantic compactos de entrada y salida para las 8 tools de Repository MCP."""

from typing import Any, Literal

from pydantic import BaseModel, Field


# --- 1. Diagnostics ---

class MovieViolationCounts(BaseModel):
    title_whitespace: int
    invalid_year: int
    invalid_runtime: int
    invalid_genres: int
    invalid_imdb_rating: int
    invalid_imdb_votes: int
    duplicate_groups: int


class ReviewViolationCounts(BaseModel):
    orphan_reviews: int
    invalid_user_reviews: int
    duplicate_vote_groups: int
    invalid_dates: int
    out_of_range_or_string_ratings: int
    suspicious_comments: int
    unrated_reviews: int


class CurationSnapshotOutput(BaseModel):
    curation_status: str
    movies_total: int
    reviews_total: int
    movies: MovieViolationCounts
    reviews: ReviewViolationCounts


AnomalousValueTarget = Literal[
    "movie_year",
    "movie_runtime",
    "movie_genres",
    "movie_imdb_rating",
    "review_date",
    "review_rating",
    "review_suspicious_comment",
]


class AnomalousValueGroup(BaseModel):
    raw_value: Any
    bson_type: str
    count: int
    sample_ids: list[str]


class DiscoverAnomalousValuesOutput(BaseModel):
    target: AnomalousValueTarget
    groups: list[AnomalousValueGroup]


class CatalogMovieSummary(BaseModel):
    id: str
    title: str
    year: int | None = None
    runtime: int | None = None
    genres: list[str] = Field(default_factory=list)
    directors: list[str] = Field(default_factory=list)
    plot: str | None = None


class SearchCatalogMoviesOutput(BaseModel):
    items: list[CatalogMovieSummary]


# --- 2. Movies Curation ---

class AnomalousMovieItem(BaseModel):
    id: str
    title: str
    violations: list[str]
    raw_fields: dict[str, Any]


class DuplicateMovieCandidate(BaseModel):
    id: str
    title: str
    year: Any = None
    runtime: Any = None
    directors: list[str] = Field(default_factory=list)
    imdb_votes: Any = None
    plot_length: int = 0


class DuplicateMovieGroup(BaseModel):
    key: str
    candidates: list[DuplicateMovieCandidate]


class AnomalousMoviesBatchOutput(BaseModel):
    focus: Literal["field_violations", "duplicate_groups"]
    items: list[AnomalousMovieItem] = Field(default_factory=list)
    duplicate_groups: list[DuplicateMovieGroup] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool = False


MovieFixField = Literal[
    "year",
    "runtime",
    "genres",
    "imdb_rating",
    "imdb_votes",
    "title",
]


class MovieFixItem(BaseModel):
    movie_id: str
    field: MovieFixField
    new_value: Any
    reason: str
    justification: str | None = None


class MovieQuarantineItem(BaseModel):
    duplicate_movie_id: str
    canonical_movie_id: str
    reason: str


class RejectedDecision(BaseModel):
    item_id: str
    reason: str


class ApplyMovieCurationOutput(BaseModel):
    applied_fixes: int
    quarantined_movies: int
    audit_logs_written: int
    rejected: list[RejectedDecision] = Field(default_factory=list)


# --- 3. Reviews Curation ---

class SuspiciousReviewItem(BaseModel):
    id: str
    user_id: str
    rating: Any = None
    comment: str
    raw_date: Any = None


class SuspiciousReviewsBatchOutput(BaseModel):
    focus: Literal["suspicious_comments", "invalid_dates"]
    items: list[SuspiciousReviewItem]
    next_cursor: str | None = None
    has_more: bool = False


class UnratedReviewItem(BaseModel):
    id: str
    movie_title: str | None = None
    comment: str


class UnratedReviewsBatchOutput(BaseModel):
    items: list[UnratedReviewItem]
    next_cursor: str | None = None
    has_more: bool = False


class ReviewInferenceDecision(BaseModel):
    review_id: str
    action: Literal["infer_rating", "remove_review"]
    rating: Any = None
    anomaly_type: Literal["llm_rating_inference", "spam_review"] | None = None
    justification: str
    confidence: float | None = None


class PurgeExactCommentRule(BaseModel):
    raw_comment: str
    reason: str


class ApplyReviewInferencesOutput(BaseModel):
    inferred_count: int
    removed_count: int
    purged_by_comment_count: int
    audit_logs_written: int
    rejected: list[RejectedDecision] = Field(default_factory=list)
