import asyncio
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.config import Settings
from app.engine.index import CatalogMovieInput, ReviewInput
from app.schemas import MovieImdb, MovieSummary

_SYSTEM_STATE_QUERY = """
query SystemStateSnapshot {
  systemState {
    curation {
      status
    }
    dataVersion
  }
}
"""

_MOVIES_CURSOR_QUERY = """
query ExportMoviesBatch($afterId: ID, $limit: Int!) {
  moviesCursor(afterId: $afterId, limit: $limit) {
    items {
      id
      title
      year
      runtime
      genres
      directors
      cast
      writers
      plot
      fullplot
      poster
      imdb {
        rating
        votes
      }
      released
      rated
    }
    nextCursor
    hasMore
  }
}
"""

_REVIEWS_CURSOR_QUERY = """
query ExportReviewsBatch($afterId: ID, $limit: Int!) {
  reviewsCursor(afterId: $afterId, limit: $limit, onlyRated: true) {
    items {
      id
      movieId
      userId
      rating
      comment
    }
    nextCursor
    hasMore
  }
}
"""


class RepositoryError(RuntimeError):
    """Falla de comunicación o respuesta de error GraphQL desde Repository."""


@dataclass(frozen=True)
class SystemStateSnapshot:
    curation_status: str
    data_version: str | None = None


class RepositoryClient(Protocol):
    async def fetch_system_state(self) -> SystemStateSnapshot: ...

    async def fetch_all_movies(self) -> list[CatalogMovieInput]: ...

    async def fetch_all_reviews(self) -> list[ReviewInput]: ...

    async def close(self) -> None: ...


class GraphQLRepositoryClient:
    """Cliente HTTP/GraphQL asíncrono hacia `POST /internal/graphql` de Repository."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._endpoint = f"{settings.repository_url}/internal/graphql"
        self._owns_client = http_client is None
        self._client: httpx.AsyncClient | None = http_client

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._settings.repository_timeout_ms / 1000.0)
            )
        return self._client

    async def close(self) -> None:
        if self._owns_client and self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _execute(
        self, query: str, variables: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        client = self._get_client()
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = await client.post(
                    self._endpoint,
                    json={"query": query, "variables": variables or {}},
                )
                resp.raise_for_status()
                body = resp.json()
                if body.get("errors"):
                    first_msg = body["errors"][0].get("message", "Error GraphQL en Repository")
                    raise RepositoryError(first_msg)
                data = body.get("data")
                if not isinstance(data, dict):
                    raise RepositoryError("Respuesta GraphQL sin objeto 'data'.")
                return data
            except (httpx.HTTPError, ValueError, RepositoryError) as exc:
                last_exc = exc
                if attempt < 2:
                    await asyncio.sleep(0.25 * (2**attempt))
        raise RepositoryError(f"Error consultando Repository: {last_exc}") from last_exc

    async def fetch_system_state(self) -> SystemStateSnapshot:
        data = await self._execute(_SYSTEM_STATE_QUERY)
        state = data.get("systemState") or {}
        curation = state.get("curation") or {}
        status = str(curation.get("status") or "pending").strip().lower()
        raw_dv = state.get("dataVersion")
        data_version = str(raw_dv).strip() if raw_dv else None
        return SystemStateSnapshot(curation_status=status, data_version=data_version)

    async def fetch_all_movies(self) -> list[CatalogMovieInput]:
        movies: list[CatalogMovieInput] = []
        after_id: str | None = None
        batch_size = self._settings.repository_movies_batch_size

        while True:
            data = await self._execute(
                _MOVIES_CURSOR_QUERY,
                {"afterId": after_id, "limit": batch_size},
            )
            batch = data.get("moviesCursor") or {}
            items = batch.get("items") or []

            for raw in items:
                raw_imdb = raw.get("imdb")
                imdb_obj = (
                    MovieImdb(
                        rating=raw_imdb.get("rating"),
                        votes=raw_imdb.get("votes"),
                    )
                    if isinstance(raw_imdb, dict)
                    else None
                )
                summary = MovieSummary(
                    id=str(raw["id"]),
                    title=str(raw.get("title") or ""),
                    year=raw.get("year"),
                    runtime=raw.get("runtime"),
                    genres=[str(g) for g in (raw.get("genres") or [])],
                    directors=[str(d) for d in (raw.get("directors") or [])],
                    cast=[str(c) for c in (raw.get("cast") or [])],
                    plot=raw.get("plot"),
                    fullplot=raw.get("fullplot"),
                    poster=raw.get("poster"),
                    imdb=imdb_obj,
                    released=raw.get("released"),
                    rated=raw.get("rated"),
                )
                writers = tuple(str(w) for w in (raw.get("writers") or []))
                movies.append(CatalogMovieInput(summary=summary, writers=writers))

            has_more = bool(batch.get("hasMore"))
            next_cursor = batch.get("nextCursor")
            if not has_more or not next_cursor or not items:
                break
            after_id = str(next_cursor)

        return movies

    async def fetch_all_reviews(self) -> list[ReviewInput]:
        reviews: list[ReviewInput] = []
        after_id: str | None = None
        batch_size = self._settings.repository_reviews_batch_size

        while True:
            data = await self._execute(
                _REVIEWS_CURSOR_QUERY,
                {"afterId": after_id, "limit": batch_size},
            )
            batch = data.get("reviewsCursor") or {}
            items = batch.get("items") or []

            for raw in items:
                rating = raw.get("rating")
                if rating is None:
                    continue
                reviews.append(
                    ReviewInput(
                        movie_id=str(raw["movieId"]),
                        user_id=str(raw["userId"]),
                        rating=int(rating),
                        comment=str(raw.get("comment") or ""),
                    )
                )

            has_more = bool(batch.get("hasMore"))
            next_cursor = batch.get("nextCursor")
            if not has_more or not next_cursor or not items:
                break
            after_id = str(next_cursor)

        return reviews


class MockRepositoryClient:
    """Cliente en memoria para pruebas unitarias y de contrato sin red."""

    def __init__(
        self,
        movies: list[CatalogMovieInput] | None = None,
        reviews: list[ReviewInput] | None = None,
        curation_status: str = "pending",
        data_version: str | None = "v1",
    ) -> None:
        self.movies = list(movies or [])
        self.reviews = list(reviews or [])
        self.curation_status = curation_status
        self.data_version = data_version
        self.fetch_movies_calls = 0
        self.fetch_reviews_calls = 0

    async def fetch_system_state(self) -> SystemStateSnapshot:
        return SystemStateSnapshot(
            curation_status=self.curation_status,
            data_version=self.data_version,
        )

    async def fetch_all_movies(self) -> list[CatalogMovieInput]:
        self.fetch_movies_calls += 1
        return list(self.movies)

    async def fetch_all_reviews(self) -> list[ReviewInput]:
        self.fetch_reviews_calls += 1
        return list(self.reviews)

    async def close(self) -> None:
        return None
