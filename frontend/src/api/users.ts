import { apiFetch } from './client'
import type { UserReviewsResponse, UsersResponse } from '../types/user'

export async function fetchUsers(
  query = '',
  signal?: AbortSignal,
): Promise<UsersResponse> {
  const trimmed = query.trim()

  const searchParams = new URLSearchParams()
  if (trimmed) {
    searchParams.set('q', trimmed)
  }
  const qs = searchParams.toString()
  const path = qs ? `/users?${qs}` : '/users'

  return apiFetch<UsersResponse>(path, { signal })
}

export interface UserReviewsParams {
  /** Calificación mínima (1–5). */
  minRating?: number
  limit?: number
}

/** Reseñas del usuario con `rating >= minRating`, de mayor a menor calificación y luego más recientes. */
export async function fetchUserReviews(
  userId: string,
  params: UserReviewsParams = {},
  signal?: AbortSignal,
): Promise<UserReviewsResponse> {
  const searchParams = new URLSearchParams()
  if (params.minRating !== undefined) searchParams.set('minRating', String(params.minRating))
  if (params.limit !== undefined) searchParams.set('limit', String(params.limit))
  const qs = searchParams.toString()
  const path = `/users/${encodeURIComponent(userId)}/reviews${qs ? `?${qs}` : ''}`
  return apiFetch<UserReviewsResponse>(path, { signal })
}
