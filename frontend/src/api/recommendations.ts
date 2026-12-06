import { apiFetch, USE_MOCKS } from './client'
import { getMockRecommendations, getMockSimilarMovies } from '../mocks/recommendations'
import type { Movie } from '../types/catalog'
import type {
  RecommendationsResponse,
  SimilarMoviesResponse,
} from '../types/recommendation'

export async function fetchRecommendations(
  userId?: string | null,
  signal?: AbortSignal,
): Promise<RecommendationsResponse> {
  const normalizedUserId = userId?.trim() || null

  if (USE_MOCKS) {
    return getMockRecommendations(normalizedUserId)
  }

  const searchParams = new URLSearchParams()
  if (normalizedUserId) {
    searchParams.set('userId', normalizedUserId)
  }
  const qs = searchParams.toString()
  const path = qs ? `/recommendations?${qs}` : '/recommendations'

  const response = await apiFetch<RecommendationsResponse | Movie[]>(path, { signal })

  if (Array.isArray(response)) {
    return {
      items: response,
      strategy: normalizedUserId ? 'personalized' : 'popular',
      userId: normalizedUserId,
    }
  }

  return response
}

export async function fetchSimilarMovies(
  movieId: string,
  signal?: AbortSignal,
): Promise<SimilarMoviesResponse> {
  if (USE_MOCKS) {
    return getMockSimilarMovies(movieId)
  }

  const response = await apiFetch<SimilarMoviesResponse | Movie[]>(
    `/movies/${encodeURIComponent(movieId)}/similar`,
    { signal },
  )

  if (Array.isArray(response)) {
    return {
      items: response,
      movieId,
    }
  }

  return response
}
