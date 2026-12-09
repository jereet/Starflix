import type { ApiErrorBody } from '../types/catalog'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api'

/** Segundos de espera por defecto cuando una respuesta `423` no trae `Retry-After` válido. */
export const DEFAULT_RETRY_AFTER_SECONDS = 10

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: string
  /** Segundos sugeridos por el header `Retry-After` (o el valor por defecto). */
  readonly retryAfterSeconds: number

  constructor(
    status: number,
    code: string,
    message: string,
    retryAfterSeconds: number = DEFAULT_RETRY_AFTER_SECONDS,
  ) {
    super(message)
    this.name = 'ApiRequestError'
    this.status = status
    this.code = code
    this.retryAfterSeconds = retryAfterSeconds
  }
}

/** Indica si el error corresponde a una funcionalidad bloqueada (`423 Locked`). */
export function isLockedError(error: unknown): error is ApiRequestError {
  return error instanceof ApiRequestError && error.status === 423
}

export function parseRetryAfter(raw: string | null | undefined): number {
  if (!raw) return DEFAULT_RETRY_AFTER_SECONDS
  const trimmed = raw.trim()
  if (!/^\d+(\.\d+)?$/.test(trimmed)) return DEFAULT_RETRY_AFTER_SECONDS
  const parsed = Number(trimmed)
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : DEFAULT_RETRY_AFTER_SECONDS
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
      // Cuerpo de error no JSON: se conserva el mensaje por defecto
    }

    throw new ApiRequestError(
      response.status,
      code,
      message,
      parseRetryAfter(response.headers.get('Retry-After')),
    )
  }

  return (await response.json()) as T
}
