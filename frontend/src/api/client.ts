import type { ApiErrorBody } from '../types/catalog'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api'

/**
 * When `VITE_USE_MOCKS` is `'false'`, calls go to the real `api-gateway` under `/api`.
 * By default in local standalone frontend development, mocked service data is used.
 */
export const USE_MOCKS = import.meta.env.VITE_USE_MOCKS !== 'false'

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...init?.headers,
    },
  })

  if (!response.ok) {
    let code = 'HTTP_ERROR'
    let message = `No se pudo completar la solicitud (${response.status}).`

    try {
      const body = (await response.json()) as Partial<ApiErrorBody>
      if (body.error?.code) code = body.error.code
      if (body.error?.message) message = body.error.message
    } catch {
      // Non-JSON error body; keep fallback message
    }

    throw new ApiRequestError(response.status, code, message)
  }

  return (await response.json()) as T
}
