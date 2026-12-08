import { apiFetch } from './client'
import type { Movie } from '../types/catalog'
import type {
  RecommendationsResponse,
  SimilarMoviesResponse,
} from '../types/recommendation'

export interface RecommendationsOptions {
  /** Cantidad pedida (el servicio admite hasta 50; por defecto devuelve 12). */
  limit?: number
}

export async function fetchRecommendations(
  userId?: string | null,
  signal?: AbortSignal,
  options: RecommendationsOptions = {},
): Promise<RecommendationsResponse> {
  const normalizedUserId = userId?.trim() || null

  const searchParams = new URLSearchParams()
  if (normalizedUserId) {
    searchParams.set('userId', normalizedUserId)
  }
  if (options.limit !== undefined) {
    searchParams.set('limit', String(options.limit))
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
