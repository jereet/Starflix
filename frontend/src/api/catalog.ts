import { apiFetch, USE_MOCKS } from './client'
import { queryMockMovies } from '../mocks/catalog'
import type { Movie, MoviesQueryParams, PaginatedResponse } from '../types/catalog'

export const DEFAULT_MOVIES_PAGE_SIZE = 12

export async function fetchMovies(
  params: MoviesQueryParams = {},
  signal?: AbortSignal,
): Promise<PaginatedResponse<Movie>> {
  const normalized: MoviesQueryParams = {
    page: Math.max(1, params.page ?? 1),
    limit: params.limit ?? DEFAULT_MOVIES_PAGE_SIZE,
    q: params.q?.trim() || undefined,
    genre: params.genre?.trim() || undefined,
  }

  if (USE_MOCKS) {
    return queryMockMovies(normalized)
  }

  const searchParams = new URLSearchParams()
  searchParams.set('page', String(normalized.page))
  searchParams.set('limit', String(normalized.limit))
  if (normalized.q) searchParams.set('q', normalized.q)
  if (normalized.genre) searchParams.set('genre', normalized.genre)

  return apiFetch<PaginatedResponse<Movie>>(`/movies?${searchParams.toString()}`, { signal })
}
