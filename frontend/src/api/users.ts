import { apiFetch } from './client'
import type { User, UserReviewsResponse, UsersResponse } from '../types/user'

interface RawUserRecord {
  id?: string
  _id?: string
  displayName?: string
  name?: string
}

function normalizeUser(raw: RawUserRecord): User | null {
  const id = (raw.id ?? raw._id ?? '').trim()
  if (!id) return null
  return {
    id,
    displayName: (raw.displayName ?? raw.name ?? id).trim(),
  }
}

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

  const response = await apiFetch<UsersResponse | RawUserRecord[]>(path, { signal })

  if (Array.isArray(response)) {
    const items = response
      .map(normalizeUser)
      .filter((item): item is User => item !== null)
    return { items, total: items.length }
  }

  const items = (response.items as RawUserRecord[])
    .map(normalizeUser)
    .filter((item): item is User => item !== null)

  return {
    items,
    total: typeof response.total === 'number' ? response.total : items.length,
  }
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
