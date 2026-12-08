from dataclasses import dataclass

import numpy as np

from app.errors import movie_not_found
from app.schemas import (
    MovieSummary,
    RecommendationsResponse,
    RecommendationStrategy,
    SimilarMoviesResponse,
)


@dataclass(frozen=True)
class CatalogMovieInput:
    """Película leída desde Repository junto con metadatos auxiliares para indexación."""

    summary: MovieSummary
    writers: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReviewInput:
    """Valoración/reseña curada leída desde Repository."""

    movie_id: str
    user_id: str
    rating: int
    comment: str = ""


@dataclass(frozen=True)
class RecommendationIndex:
    """Estructura inmutable en memoria para servir recomendaciones en O(1) (< 2 ms)."""

    version: str
    data_version: str
    indexed_at: str
    movies: tuple[MovieSummary, ...]
    movie_id_to_idx: dict[str, int]
    user_ids: tuple[str, ...]
    user_id_to_idx: dict[str, int]
    user_review_counts: np.ndarray  # int32 (U,)
    user_rated_indices: tuple[frozenset[int], ...]
    popular_indices: np.ndarray  # int32 (K_pop,)
    user_top_indices: np.ndarray  # int32 (U, K_user), -1 = padding
    similar_top_indices: np.ndarray  # int32 (N, K_sim), -1 = padding
    min_user_reviews_for_personalized: int = 3

    @property
    def movie_count(self) -> int:
        return len(self.movies)

    @property
    def user_count(self) -> int:
        return len(self.user_ids)

    def recommend_for_user(
        self, user_id: str | None, limit: int = 12
    ) -> RecommendationsResponse:
        if self.movie_count == 0 or limit <= 0:
            strategy: RecommendationStrategy = "popular" if user_id is None else "popular"
            return RecommendationsResponse(items=[], strategy=strategy, userId=user_id)

        if user_id is None or user_id not in self.user_id_to_idx:
            items = self._select_popular(excluded=frozenset(), limit=limit)
            return RecommendationsResponse(items=items, strategy="popular", userId=user_id)

        u_idx = self.user_id_to_idx[user_id]
        rated = self.user_rated_indices[u_idx]
        review_count = int(self.user_review_counts[u_idx])

        if review_count < self.min_user_reviews_for_personalized:
            items = self._select_popular(excluded=rated, limit=limit)
            return RecommendationsResponse(items=items, strategy="popular", userId=user_id)

        chosen_indices: list[int] = []
        chosen_set: set[int] = set()
        for raw_idx in self.user_top_indices[u_idx]:
            m_idx = int(raw_idx)
            if m_idx < 0 or m_idx >= self.movie_count:
                continue
            if m_idx in rated or m_idx in chosen_set:
                continue
            chosen_indices.append(m_idx)
            chosen_set.add(m_idx)
            if len(chosen_indices) >= limit:
                break

        if len(chosen_indices) < limit:
            fallback_excluded = rated | chosen_set
            extra = self._select_popular_indices(
                excluded=fallback_excluded,
                limit=limit - len(chosen_indices),
            )
            chosen_indices.extend(extra)

        items = [self.movies[i] for i in chosen_indices]
        return RecommendationsResponse(
            items=items,
            strategy="personalized",
            userId=user_id,
        )

    def similar_for_movie(self, movie_id: str, limit: int = 10) -> SimilarMoviesResponse:
        normalized_id = movie_id.strip().lower()
        if normalized_id not in self.movie_id_to_idx:
            raise movie_not_found(normalized_id)

        src_idx = self.movie_id_to_idx[normalized_id]
        canonical_id = self.movies[src_idx].id
        if limit <= 0 or self.movie_count <= 1:
            return SimilarMoviesResponse(items=[], movieId=canonical_id)

        items: list[MovieSummary] = []
        seen: set[int] = {src_idx}
        for raw_idx in self.similar_top_indices[src_idx]:
            m_idx = int(raw_idx)
            if m_idx < 0 or m_idx >= self.movie_count or m_idx in seen:
                continue
            seen.add(m_idx)
            items.append(self.movies[m_idx])
            if len(items) >= limit:
                break

        return SimilarMoviesResponse(items=items, movieId=canonical_id)

    def _select_popular_indices(
        self, excluded: frozenset[int] | set[int], limit: int
    ) -> list[int]:
        selected: list[int] = []
        selected_set: set[int] = set()
        for raw_idx in self.popular_indices:
            m_idx = int(raw_idx)
            if 0 <= m_idx < self.movie_count and m_idx not in excluded and m_idx not in selected_set:
                selected.append(m_idx)
                selected_set.add(m_idx)
                if len(selected) >= limit:
                    return selected

        if len(selected) < limit:
            for m_idx in range(self.movie_count):
                if m_idx not in excluded and m_idx not in selected_set:
                    selected.append(m_idx)
                    if len(selected) >= limit:
                        break
        return selected

    def _select_popular(
        self, excluded: frozenset[int] | set[int], limit: int
    ) -> list[MovieSummary]:
        return [self.movies[i] for i in self._select_popular_indices(excluded, limit)]
