from typing import Literal

from pydantic import BaseModel, Field

RecommendationStrategy = Literal["personalized", "popular", "content"]
IndexLifecycleStatus = Literal["pending", "indexing", "ready"]
RabbitMQConnectionStatus = Literal["connected", "reconnecting", "mock"]


class MovieImdb(BaseModel):
    rating: float | None = None
    votes: int | None = None


class MovieSummary(BaseModel):
    """Proyección de película idéntica al contrato MovieSummary de catalog-service y frontend."""

    id: str
    title: str
    year: int | None = None
    runtime: int | None = None
    genres: list[str] = Field(default_factory=list)
    directors: list[str] = Field(default_factory=list)
    cast: list[str] = Field(default_factory=list)
    plot: str | None = None
    fullplot: str | None = None
    poster: str | None = None
    imdb: MovieImdb | None = None
    released: str | None = None
    rated: str | None = None


class RecommendationsResponse(BaseModel):
    items: list[MovieSummary]
    strategy: RecommendationStrategy
    userId: str | None = None


class SimilarMoviesResponse(BaseModel):
    items: list[MovieSummary]
    movieId: str


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: Literal["recommendation-service"] = "recommendation-service"
    indexStatus: IndexLifecycleStatus
    version: str | None = None
    dataVersion: str | None = None
    indexedAt: str | None = None
    rabbitmq: RabbitMQConnectionStatus
