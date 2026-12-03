import { apiFetch, ApiRequestError, USE_MOCKS } from './client'
import { getMockMovieById, queryMockMovieReviews, queryMockMovies } from '../mocks/catalog'
import type {
  Movie,
  MovieReviewsQueryParams,
  MoviesQueryParams,
  PaginatedResponse,
  Review,
} from '../types/catalog'
import { toMovieSlug } from '../utils/slug'

export const DEFAULT_MOVIES_PAGE_SIZE = 12
export const DEFAULT_REVIEWS_PAGE_SIZE = 5

const OBJECT_ID_REGEX = /^[a-f0-9]{24}$/i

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

export async function fetchMovieById(
  slugOrId: string,
  signal?: AbortSignal,
  preferredId?: string,
): Promise<Movie> {
  if (USE_MOCKS) {
    const movie =
      (preferredId ? getMockMovieById(preferredId) : null) ?? getMockMovieById(slugOrId)
    if (!movie) {
      throw new ApiRequestError(404, 'MOVIE_NOT_FOUND', 'La película solicitada no existe.')
    }
    return movie
  }

  if (preferredId) {
    return apiFetch<Movie>(`/movies/${encodeURIComponent(preferredId)}`, { signal })
  }

  if (OBJECT_ID_REGEX.test(slugOrId)) {
    return apiFetch<Movie>(`/movies/${encodeURIComponent(slugOrId)}`, { signal })
  }

  // Direct navigation by slug (e.g. /movies/blade-runner): resolve via catalog search
  const normalizedSlug = toMovieSlug(slugOrId)
  const searchQuery = normalizedSlug.replace(/-/g, ' ')
  const results = await fetchMovies({ q: searchQuery, page: 1, limit: 20 }, signal)
  const match = results.items.find((item) => toMovieSlug(item.title) === normalizedSlug)

  if (!match) {
    throw new ApiRequestError(404, 'MOVIE_NOT_FOUND', 'La película solicitada no existe.')
  }

  return apiFetch<Movie>(`/movies/${encodeURIComponent(match.id)}`, { signal })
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

  if (USE_MOCKS) {
    return queryMockMovieReviews(movieId, normalized)
  }

  const searchParams = new URLSearchParams()
  searchParams.set('page', String(normalized.page))
  searchParams.set('limit', String(normalized.limit))

  return apiFetch<PaginatedResponse<Review>>(
    `/movies/${encodeURIComponent(movieId)}/reviews?${searchParams.toString()}`,
    { signal },
  )
}
