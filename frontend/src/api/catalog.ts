import { apiFetch } from './client'
import type {
  Movie,
  MovieReviewsQueryParams,
  MoviesQueryParams,
  PaginatedResponse,
  Review,
} from '../types/catalog'

export const DEFAULT_MOVIES_PAGE_SIZE = 48
export const DEFAULT_REVIEWS_PAGE_SIZE = 5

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

  const searchParams = new URLSearchParams()
  searchParams.set('page', String(normalized.page))
  searchParams.set('limit', String(normalized.limit))
  if (normalized.q) searchParams.set('q', normalized.q)
  if (normalized.genre) searchParams.set('genre', normalized.genre)

  return apiFetch<PaginatedResponse<Movie>>(`/movies?${searchParams.toString()}`, { signal })
}

export async function fetchMovieById(id: string, signal?: AbortSignal): Promise<Movie> {
  return apiFetch<Movie>(`/movies/${encodeURIComponent(id)}`, { signal })
}

export async function fetchMovieReviews(
  movieId: string,
  params: MovieReviewsQueryParams = {},
  signal?: AbortSignal,
): Promise<PaginatedResponse<Review>> {
  const normalized: MovieReviewsQueryParams = {
    page: Math.max(1, params.page ?? 1),
    limit: params.limit ?? DEFAULT_REVIEWS_PAGE_SIZE,
  }

  const searchParams = new URLSearchParams()
  searchParams.set('page', String(normalized.page))
  searchParams.set('limit', String(normalized.limit))

  return apiFetch<PaginatedResponse<Review>>(
    `/movies/${encodeURIComponent(movieId)}/reviews?${searchParams.toString()}`,
    { signal },
  )
}
