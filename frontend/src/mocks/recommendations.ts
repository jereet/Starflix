import type { Movie } from '../types/catalog'
import type {
  RecommendationsResponse,
  SimilarMoviesResponse,
} from '../types/recommendation'
import { getMockMovieById, MOCK_MOVIES, MOCK_REVIEWS } from './catalog'

const DEFAULT_RECOMMENDATIONS_LIMIT = 12
const DEFAULT_SIMILAR_LIMIT = 10

function weightedPopularityScore(movie: Movie): number {
  const rating = movie.imdb?.rating ?? 6.0
  const votes = movie.imdb?.votes ?? 500
  const minVotes = 50_000
  const globalAvg = 7.5
  return (votes / (votes + minVotes)) * rating + (minVotes / (votes + minVotes)) * globalAvg
}

export function getMockRecommendations(
  userId?: string | null,
  limit = DEFAULT_RECOMMENDATIONS_LIMIT,
): RecommendationsResponse {
  const normalizedUserId = userId?.trim() || null
  const safeLimit = Math.max(1, Math.floor(limit))

  if (!normalizedUserId) {
    const popular = [...MOCK_MOVIES]
      .sort((a, b) => weightedPopularityScore(b) - weightedPopularityScore(a))
      .slice(0, safeLimit)

    return {
      items: popular,
      strategy: 'popular',
      userId: null,
    }
  }

  const userReviews = MOCK_REVIEWS.filter((review) => review.userId === normalizedUserId)

  if (userReviews.length === 0) {
    const popular = [...MOCK_MOVIES]
      .sort((a, b) => weightedPopularityScore(b) - weightedPopularityScore(a))
      .slice(0, safeLimit)

    return {
      items: popular,
      strategy: 'popular',
      userId: normalizedUserId,
    }
  }

  const ratedMovieIds = new Set(userReviews.map((review) => review.movieId))
  const genreAffinity = new Map<string, number>()

  for (const review of userReviews) {
    const movie = getMockMovieById(review.movieId)
    if (!movie) continue
    const ratingWeight = (review.rating ?? 3) - 2.5 // positive for >=3, negative for 1-2
    for (const genre of movie.genres) {
      const key = genre.toLowerCase()
      genreAffinity.set(key, (genreAffinity.get(key) ?? 0) + ratingWeight)
    }
  }

  const candidates = MOCK_MOVIES.filter((movie) => !ratedMovieIds.has(movie.id))
    .map((movie) => {
      const affinityScore = movie.genres.reduce(
        (acc, genre) => acc + (genreAffinity.get(genre.toLowerCase()) ?? 0),
        0,
      )
      const baseScore = weightedPopularityScore(movie)
      return { movie, score: affinityScore * 2.5 + baseScore }
    })
    .sort((a, b) => b.score - a.score)
    .slice(0, safeLimit)
    .map((entry) => entry.movie)

  return {
    items: candidates,
    strategy: 'personalized',
    userId: normalizedUserId,
  }
}

export function getMockSimilarMovies(
  movieId: string,
  limit = DEFAULT_SIMILAR_LIMIT,
): SimilarMoviesResponse {
  const safeLimit = Math.max(1, Math.floor(limit))
  const sourceMovie = getMockMovieById(movieId)

  if (!sourceMovie) {
    return { items: [], movieId }
  }

  const sourceGenres = new Set(sourceMovie.genres.map((genre) => genre.toLowerCase()))
  const sourceDirectors = new Set(
    sourceMovie.directors.map((director) => director.toLowerCase()),
  )

  const scored = MOCK_MOVIES.filter((candidate) => candidate.id !== sourceMovie.id)
    .map((candidate) => {
      const sharedGenres = candidate.genres.filter((genre) =>
        sourceGenres.has(genre.toLowerCase()),
      ).length
      const sharedDirectors = candidate.directors.filter((director) =>
        sourceDirectors.has(director.toLowerCase()),
      ).length
      const unionSize = new Set([
        ...sourceGenres,
        ...candidate.genres.map((genre) => genre.toLowerCase()),
      ]).size
      const jaccard = unionSize > 0 ? sharedGenres / unionSize : 0
      const ratingBonus = (candidate.imdb?.rating ?? 6) * 0.05
      const score = jaccard * 3 + sharedDirectors * 2 + ratingBonus

      return { movie: candidate, sharedGenres, sharedDirectors, score }
    })
    .filter((entry) => entry.sharedGenres > 0 || entry.sharedDirectors > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, safeLimit)
    .map((entry) => entry.movie)

  return {
    items: scored,
    movieId: sourceMovie.id,
  }
}
