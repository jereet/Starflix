import { apiFetch } from './client'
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

  return apiFetch<RecommendationsResponse>(path, { signal })
}

export async function fetchSimilarMovies(
  movieId: string,
  signal?: AbortSignal,
): Promise<SimilarMoviesResponse> {
  return apiFetch<SimilarMoviesResponse>(`/movies/${encodeURIComponent(movieId)}/similar`, {
    signal,
  })
}
