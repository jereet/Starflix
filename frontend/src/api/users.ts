import { apiFetch, USE_MOCKS } from './client'
import { DEFAULT_USERS_DROPDOWN_LIMIT, queryMockUsers } from '../mocks/users'
import type { User, UsersResponse } from '../types/user'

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

  if (USE_MOCKS) {
    return queryMockUsers(trimmed, DEFAULT_USERS_DROPDOWN_LIMIT)
  }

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
