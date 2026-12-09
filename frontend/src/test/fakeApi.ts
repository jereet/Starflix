import { vi } from 'vitest'
import type { AuditAnomalyType, AuditEntry, AuditSummary } from '../types/audit'
import type { Movie, PaginatedResponse, Review } from '../types/catalog'
import type { InteractionAcceptedResponse } from '../types/interaction'
import { createEmptyAuditCounts } from '../constants/audit'
import { toMovieSlug } from '../utils/slug'
import { FIXTURE_AUDIT_ENTRIES } from './fixtures/audit'
import { FIXTURE_MOVIES, FIXTURE_REVIEWS } from './fixtures/catalog'
import { FIXTURE_USERS } from './fixtures/users'

/**
 * Backend simulado para tests: reemplaza `fetch` global y responde con el contrato HTTP
 * real del `api-gateway` (`/api/*`, errores `{ error: { code, message } }`, `423` + `Retry-After`).
 */

export interface RecordedRequest {
  method: string
  path: string
  search: URLSearchParams
  body: unknown
}

export interface FakeApi {
  /** Funcionalidades bloqueadas: responden `423` con `Retry-After`. */
  locked: { recommendations: boolean; interactions: boolean }
  retryAfter: string
  /**
   * `POST /api/ai/translate`: traduce cada texto como `[<idioma>] <texto>`. `failWith` simula
   * errores (p. ej. `503 UPSTREAM_UNAVAILABLE` por timeout del Gateway o `503 LLM_UNAVAILABLE`).
   */
  translate: { failWith: { status: number; code: string; message: string } | null }
  reviews: Review[]
  requests: RecordedRequest[]
  fetch: ReturnType<typeof vi.fn>
  requestsTo: (path: string, method?: string) => RecordedRequest[]
}

let current: FakeApi | null = null

export function getFakeApi(): FakeApi {
  if (!current) throw new Error('El backend simulado no está instalado.')
  return current
}

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

function errorResponse(
  status: number,
  code: string,
  message: string,
  headers: Record<string, string> = {},
): Response {
  return json({ error: { code, message } }, status, headers)
}

function paginate<T>(items: T[], pageRaw: string | null, limitRaw: string | null, defaultLimit: number): PaginatedResponse<T> {
  const page = Math.max(1, Number.parseInt(pageRaw ?? '1', 10) || 1)
  const limit = Math.max(1, Number.parseInt(limitRaw ?? String(defaultLimit), 10) || defaultLimit)
  const total = items.length
  const totalPages = total === 0 ? 0 : Math.ceil(total / limit)
  const start = (page - 1) * limit
  return {
    items: items.slice(start, start + limit),
    page,
    limit,
    total,
    totalPages,
    hasNextPage: page < totalPages,
    hasPrevPage: page > 1 && totalPages > 0,
  }
}

function findMovie(idOrSlug: string): Movie | undefined {
  return FIXTURE_MOVIES.find(
    (movie) => movie.id === idOrSlug || toMovieSlug(movie.title) === idOrSlug.toLowerCase(),
  )
}

function queryMovies(search: URLSearchParams): PaginatedResponse<Movie> {
  const query = (search.get('q') ?? '').trim().toLowerCase()
  const genres = (search.get('genre') ?? '')
    .split(',')
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean)
  const filtered = FIXTURE_MOVIES.filter((movie) => {
    const matchesQuery = !query || movie.title.toLowerCase().includes(query)
    const matchesGenre =
      genres.length === 0 || movie.genres.some((genre) => genres.includes(genre.toLowerCase()))
    return matchesQuery && matchesGenre
  })
  return paginate(filtered, search.get('page'), search.get('limit'), 48)
}

function recommendationsFor(api: FakeApi, userId: string | null, limit: number): Movie[] {
  const rated = new Set(
    api.reviews.filter((review) => userId && review.userId === userId).map((r) => r.movieId),
  )
  return FIXTURE_MOVIES.filter((movie) => !rated.has(movie.id))
    .sort((a, b) => (b.imdb?.rating ?? 0) - (a.imdb?.rating ?? 0))
    .slice(0, limit)
}

function similarTo(movie: Movie): Movie[] {
  const genres = new Set(movie.genres)
  return FIXTURE_MOVIES.filter(
    (candidate) => candidate.id !== movie.id && candidate.genres.some((g) => genres.has(g)),
  ).slice(0, 10)
}

function auditSummary(): AuditSummary {
  const byType = createEmptyAuditCounts()
  for (const entry of FIXTURE_AUDIT_ENTRIES) byType[entry.anomalyType] += 1
  return {
    runId: 'run_20261204_001',
    curationStatus: 'done',
    totalRecords: FIXTURE_AUDIT_ENTRIES.length,
    byType,
    updatedAt: FIXTURE_AUDIT_ENTRIES[0]?.createdAt ?? null,
  }
}

function auditEntries(search: URLSearchParams): PaginatedResponse<AuditEntry> {
  const type = search.get('type') as AuditAnomalyType | null
  const filtered = type
    ? FIXTURE_AUDIT_ENTRIES.filter((entry) => entry.anomalyType === type)
    : FIXTURE_AUDIT_ENTRIES
  return paginate(filtered, search.get('page'), search.get('limit'), 8)
}

let interactionSequence = 1

function route(api: FakeApi, method: string, path: string, search: URLSearchParams, body: unknown): Response {
  const lockedHeaders = { 'Retry-After': api.retryAfter }

  if (method === 'GET' && path === '/api/movies') {
    return json(queryMovies(search))
  }

  const similarMatch = path.match(/^\/api\/movies\/([^/]+)\/similar$/)
  if (method === 'GET' && similarMatch) {
    if (api.locked.recommendations) {
      return errorResponse(423, 'RECOMMENDATIONS_INDEXING', 'Recomendaciones en preparación.', lockedHeaders)
    }
    const movie = findMovie(decodeURIComponent(similarMatch[1]))
    return json({ items: movie ? similarTo(movie) : [], movieId: similarMatch[1] })
  }

  const reviewsMatch = path.match(/^\/api\/movies\/([^/]+)\/reviews$/)
  if (method === 'GET' && reviewsMatch) {
    const movieId = decodeURIComponent(reviewsMatch[1])
    const matching = api.reviews
      .filter((review) => review.movieId === movieId)
      .sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime())
    return json(paginate(matching, search.get('page'), search.get('limit'), 5))
  }

  const movieMatch = path.match(/^\/api\/movies\/([^/]+)$/)
  if (method === 'GET' && movieMatch) {
    const movie = findMovie(decodeURIComponent(movieMatch[1]))
    return movie
      ? json(movie)
      : errorResponse(404, 'MOVIE_NOT_FOUND', 'La película solicitada no existe.')
  }

  if (method === 'GET' && path === '/api/users') {
    const query = (search.get('q') ?? '').trim().toLowerCase()
    const filtered = query
      ? FIXTURE_USERS.filter(
          (user) =>
            user.id.toLowerCase().includes(query) ||
            user.displayName.toLowerCase().includes(query),
        )
      : FIXTURE_USERS
    return json({ items: filtered.slice(0, 30), total: filtered.length })
  }

  const userReviewsMatch = path.match(/^\/api\/users\/([^/]+)\/reviews$/)
  if (method === 'GET' && userReviewsMatch) {
    const userId = decodeURIComponent(userReviewsMatch[1])
    const minRating = Number.parseInt(search.get('minRating') ?? '1', 10) || 1
    const limit = Number.parseInt(search.get('limit') ?? '10', 10) || 10
    const items = api.reviews
      .filter((review) => review.userId === userId && (review.rating ?? 0) >= minRating)
      .flatMap((review) => {
        const movie = findMovie(review.movieId)
        return movie ? [{ ...review, movieTitle: movie.title }] : []
      })
      .sort(
        (a, b) =>
          (b.rating ?? 0) - (a.rating ?? 0) ||
          new Date(b.date).getTime() - new Date(a.date).getTime(),
      )
      .slice(0, limit)
    return json({ items })
  }

  if (method === 'GET' && path === '/api/recommendations') {
    if (api.locked.recommendations) {
      return errorResponse(423, 'RECOMMENDATIONS_INDEXING', 'Recomendaciones en preparación.', lockedHeaders)
    }
    const userId = search.get('userId')
    const limit = Number.parseInt(search.get('limit') ?? '12', 10) || 12
    return json({
      items: recommendationsFor(api, userId, limit),
      strategy: userId ? 'personalized' : 'popular',
      userId,
    })
  }

  if (path === '/api/interactions') {
    if (api.locked.interactions) {
      return errorResponse(423, 'SYSTEM_NOT_READY', 'Interacciones no habilitadas.', lockedHeaders)
    }

    if (method === 'GET') {
      const review =
        api.reviews.find(
          (item) =>
            item.movieId === search.get('movieId') && item.userId === search.get('userId'),
        ) ?? null
      return json({ review })
    }

    if (method === 'POST') {
      const payload = body as { movie_id: string; user_id: string; rating: number; comment: string }
      const queuedAt = new Date().toISOString()
      const receipt: InteractionAcceptedResponse = {
        interactionId: `int_${String(interactionSequence++).padStart(6, '0')}`,
        status: 'queued',
        movieId: payload.movie_id,
        userId: payload.user_id,
        rating: payload.rating,
        comment: payload.comment,
        queuedAt,
      }
      // Simula al interaction-worker persistiendo el voto (upsert por usuario y película)
      const existing = api.reviews.findIndex(
        (item) => item.movieId === receipt.movieId && item.userId === receipt.userId,
      )
      const persisted: Review = {
        id: existing >= 0 ? api.reviews[existing].id : receipt.interactionId,
        movieId: receipt.movieId,
        userId: receipt.userId,
        userName:
          FIXTURE_USERS.find((user) => user.id === receipt.userId)?.displayName ?? receipt.userId,
        rating: receipt.rating,
        comment: receipt.comment,
        date: queuedAt,
        source: 'user',
      }
      if (existing >= 0) api.reviews[existing] = persisted
      else api.reviews.unshift(persisted)
      return json(receipt, 202)
    }
  }

  if (method === 'POST' && path === '/api/ai/translate') {
    if (api.translate.failWith) {
      const { status, code, message } = api.translate.failWith
      return errorResponse(status, code, message)
    }
    const payload = body as { text?: string; texts?: string[]; targetLanguage?: string }
    const language = payload.targetLanguage ?? ''
    if (!language || (!payload.text && !payload.texts?.length)) {
      return errorResponse(400, 'BAD_USER_INPUT', 'Solicitud de traducción inválida.')
    }
    const translate = (text: string) => `[${language}] ${text}`
    if (payload.texts) {
      return json({
        translations: payload.texts.map((text) => ({ translatedText: translate(text), cached: false })),
        targetLanguage: language,
        cachedCount: 0,
        model: 'fake-llm',
      })
    }
    return json({
      translatedText: translate(payload.text ?? ''),
      targetLanguage: language,
      cached: false,
      model: 'fake-llm',
    })
  }

  if (method === 'GET' && path === '/api/audit/summary') {
    return json(auditSummary())
  }

  if (method === 'GET' && path === '/api/audit/entries') {
    return json(auditEntries(search))
  }

  return errorResponse(404, 'NOT_FOUND', `Ruta no simulada: ${method} ${path}`)
}

export function installFakeApi(): FakeApi {
  const api: FakeApi = {
    locked: { recommendations: false, interactions: false },
    retryAfter: '10',
    translate: { failWith: null },
    reviews: FIXTURE_REVIEWS.map((review) => ({ ...review })),
    requests: [],
    fetch: vi.fn(),
    requestsTo(path, method) {
      return this.requests.filter(
        (request) => request.path === path && (!method || request.method === method),
      )
    },
  }

  api.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const rawUrl = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    const url = new URL(rawUrl, 'http://localhost')
    const method = (init?.method ?? 'GET').toUpperCase()
    const body = typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined
    if (init?.signal?.aborted) {
      throw new DOMException('Aborted', 'AbortError')
    }
    api.requests.push({ method, path: url.pathname, search: url.searchParams, body })
    return route(api, method, url.pathname, url.searchParams, body)
  })

  vi.stubGlobal('fetch', api.fetch)
  current = api
  return api
}

/** Stub mínimo de `EventSource` para simular `GET /api/events`. */
export class FakeEventSource {
  static instances: FakeEventSource[] = []

  readonly url: string
  closed = false
  private readonly listeners = new Map<string, Set<(event: MessageEvent) => void>>()

  constructor(url: string | URL) {
    this.url = String(url)
    FakeEventSource.instances.push(this)
  }

  addEventListener(type: string, listener: (event: MessageEvent) => void): void {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set())
    this.listeners.get(type)!.add(listener)
  }

  removeEventListener(type: string, listener: (event: MessageEvent) => void): void {
    this.listeners.get(type)?.delete(listener)
  }

  close(): void {
    this.closed = true
  }

  emit(type: string, data: unknown = { dataVersion: null }): void {
    const event = new MessageEvent(type, { data: JSON.stringify(data) })
    for (const listener of this.listeners.get(type) ?? []) listener(event)
  }

  static get open(): FakeEventSource[] {
    return FakeEventSource.instances.filter((instance) => !instance.closed)
  }

  static reset(): void {
    FakeEventSource.instances = []
  }
}

export function installFakeEventSource(): void {
  FakeEventSource.reset()
  vi.stubGlobal('EventSource', FakeEventSource)
}
