import type {
  AuditAnomalyMeta,
  AuditAnomalyType,
  AuditEntriesQueryParams,
  AuditEntry,
  AuditSummary,
} from '../types/audit'
import type { PaginatedResponse } from '../types/catalog'
import { getMockCurationProgress } from './system'

export const AUDIT_ANOMALY_META: AuditAnomalyMeta[] = [
  { type: 'duplicate_movie', label: 'Películas deduplicadas', shortLabel: 'Duplicadas' },
  { type: 'invalid_year', label: 'Años normalizados', shortLabel: 'Años' },
  { type: 'invalid_runtime', label: 'Duraciones corregidas', shortLabel: 'Duraciones' },
  { type: 'invalid_genres', label: 'Géneros corregidos', shortLabel: 'Géneros' },
  { type: 'invalid_imdb_rating', label: 'Ratings IMDb ajustados', shortLabel: 'IMDb' },
  { type: 'title_whitespace', label: 'Títulos limpiados', shortLabel: 'Títulos' },
  { type: 'spam_review', label: 'Comentarios spam descartados', shortLabel: 'Spam' },
  { type: 'invalid_date', label: 'Fechas normalizadas', shortLabel: 'Fechas' },
  { type: 'orphan_review', label: 'Reseñas huérfanas eliminadas', shortLabel: 'Huérfanas' },
  { type: 'duplicate_vote', label: 'Votos duplicados consolidados', shortLabel: 'Votos dup.' },
  { type: 'llm_rating_inference', label: 'Ratings inferidos por LLM', shortLabel: 'Inferencia LLM' },
]

export const AUDIT_ANOMALY_LABELS: Record<AuditAnomalyType, string> = Object.fromEntries(
  AUDIT_ANOMALY_META.map((item) => [item.type, item.label]),
) as Record<AuditAnomalyType, string>

export function createEmptyAuditCounts(): Record<AuditAnomalyType, number> {
  return {
    duplicate_movie: 0,
    invalid_year: 0,
    invalid_runtime: 0,
    invalid_genres: 0,
    invalid_imdb_rating: 0,
    title_whitespace: 0,
    spam_review: 0,
    invalid_date: 0,
    orphan_review: 0,
    duplicate_vote: 0,
    llm_rating_inference: 0,
  }
}

export const MOCK_AUDIT_ENTRIES: AuditEntry[] = [
  {
    id: 'aud_0001',
    runId: 'run_20261204_001',
    anomalyType: 'llm_rating_inference',
    collection: 'reviews',
    documentId: '64f100000000000000000002',
    documentLabel: 'Reseña de usr_0002 · The Quiet Town',
    field: 'rating',
    before: null,
    after: 3,
    reason: 'Calificación faltante inferida semánticamente a partir del comentario.',
    llm: {
      model: 'qwen2.5:1.5b-instruct',
      confidence: 0.86,
      sourceComment:
        'Competently made, yet somewhat forgettable. Visually appealing, but the emotional core is lacking depth.',
      justification:
        'El comentario destaca aspectos visuales positivos pero señala falta de profundidad emocional, consistente con una valoración neutra/moderada de 3 estrellas.',
    },
    status: 'inferred',
    createdAt: '2026-12-04T12:14:22Z',
  },
  {
    id: 'aud_0002',
    runId: 'run_20261204_001',
    anomalyType: 'llm_rating_inference',
    collection: 'reviews',
    documentId: '64f100000000000000000004',
    documentLabel: 'Reseña de usr_0019 · Blade Runner',
    field: 'rating',
    before: null,
    after: 4,
    reason: 'Calificación faltante inferida semánticamente a partir del comentario.',
    llm: {
      model: 'qwen2.5:1.5b-instruct',
      confidence: 0.91,
      sourceComment:
        'Muy sólida en construcción de mundo y actuaciones, aunque exige paciencia en la primera mitad.',
      justification:
        'Valoración mayormente positiva sobre ambientación y elenco con una reserva menor sobre el ritmo inicial; corresponde a 4 estrellas.',
    },
    status: 'inferred',
    createdAt: '2026-12-04T12:14:19Z',
  },
  {
    id: 'aud_0003',
    runId: 'run_20261204_001',
    anomalyType: 'duplicate_movie',
    collection: 'movies',
    documentId: '64f000000000000000000003',
    documentLabel: 'The  Quiet Town  (2020)',
    field: '_id',
    before: 'movies/64f000000000000000000003',
    after: 'movies_quarantine/64f000000000000000000003',
    reason:
      'Duplicado detectado por (título normalizado="the quiet town", año=2020); movido a cuarentena conservando el registro canónico 64f000000000000000000002.',
    status: 'quarantined',
    createdAt: '2026-12-04T12:13:45Z',
  },
  {
    id: 'aud_0004',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_year',
    collection: 'movies',
    documentId: '64f000000000000000000005',
    documentLabel: 'Year With Spurious Character',
    field: 'year',
    before: '2015è',
    after: 2015,
    reason: 'Se eliminaron caracteres espurios no numéricos y se convirtió el año a entero.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:42Z',
  },
  {
    id: 'aud_0005',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_year',
    collection: 'movies',
    documentId: '64f000000000000000000004',
    documentLabel: 'Year As String',
    field: 'year',
    before: '1994',
    after: 1994,
    reason: 'Año almacenado como cadena numérica convertido a entero estándar.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:40Z',
  },
  {
    id: 'aud_0006',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_runtime',
    collection: 'movies',
    documentId: '64f000000000000000000008',
    documentLabel: 'Runtime In Hours',
    field: 'runtime',
    before: '2h 4m',
    after: 124,
    reason: 'Duración expresada en horas y minutos convertida a minutos enteros.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:38Z',
  },
  {
    id: 'aud_0007',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_runtime',
    collection: 'movies',
    documentId: '64f000000000000000000009',
    documentLabel: 'Runtime Negative',
    field: 'runtime',
    before: -180,
    after: null,
    reason: 'Duración negativa fuera de rango válido anulada a null.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:36Z',
  },
  {
    id: 'aud_0008',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_genres',
    collection: 'movies',
    documentId: '64f00000000000000000000a',
    documentLabel: 'Genres As String',
    field: 'genres',
    before: 'Action, Drama',
    after: ['Action', 'Drama'],
    reason: 'Cadena delimitada por comas normalizada a lista de géneros.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:34Z',
  },
  {
    id: 'aud_0009',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_imdb_rating',
    collection: 'movies',
    documentId: '64f00000000000000000000c',
    documentLabel: 'IMDb Invalid Rating',
    field: 'imdb.rating',
    before: 60,
    after: null,
    reason: 'Rating de IMDb fuera del rango válido 0–10 descartado.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:32Z',
  },
  {
    id: 'aud_0010',
    runId: 'run_20261204_001',
    anomalyType: 'title_whitespace',
    collection: 'movies',
    documentId: '64f000000000000000000003',
    documentLabel: 'The Quiet Town',
    field: 'title',
    before: 'The  Quiet Town ',
    after: 'The Quiet Town',
    reason: 'Se colapsaron espacios múltiples y se recortaron espacios al inicio y final.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:30Z',
  },
  {
    id: 'aud_0011',
    runId: 'run_20261204_001',
    anomalyType: 'spam_review',
    collection: 'reviews',
    documentId: '64f10000000000000000000e',
    documentLabel: 'Reseña de usr_0007',
    field: 'status',
    before: 'test',
    after: 'spam',
    reason: 'Comentario basura/de prueba sin contenido semántico marcado como spam.',
    status: 'removed',
    createdAt: '2026-12-04T12:13:25Z',
  },
  {
    id: 'aud_0012',
    runId: 'run_20261204_001',
    anomalyType: 'invalid_date',
    collection: 'reviews',
    documentId: '64f100000000000000000006',
    documentLabel: 'Reseña de usr_0006 · Blade Runner',
    field: 'date',
    before: '06/04/2024',
    after: '2024-04-06T00:00:00Z',
    reason: 'Fecha en formato DD/MM/YYYY normalizada a ISO-8601 UTC.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:20Z',
  },
  {
    id: 'aud_0013',
    runId: 'run_20261204_001',
    anomalyType: 'orphan_review',
    collection: 'reviews',
    documentId: '64f10000000000000000000a',
    documentLabel: 'Reseña de usr_0009',
    field: 'movie_id',
    before: '64f999999999999999999999',
    after: null,
    reason: 'Reseña huérfana referenciando una película inexistente en el catálogo; eliminada.',
    status: 'removed',
    createdAt: '2026-12-04T12:13:15Z',
  },
  {
    id: 'aud_0014',
    runId: 'run_20261204_001',
    anomalyType: 'duplicate_vote',
    collection: 'reviews',
    documentId: '64f100000000000000000009',
    documentLabel: 'Voto de usr_0001 · Blade Runner',
    field: '(user_id, movie_id)',
    before: '2 votos para (usr_0001, 64f000000000000000000001)',
    after: '1 voto consolidado (último vigente)',
    reason: 'Votos duplicados del mismo usuario para la misma película consolidados por fecha más reciente.',
    status: 'fixed',
    createdAt: '2026-12-04T12:13:10Z',
  },
]

function getVisibleMockAuditEntries(): {
  entries: AuditEntry[]
  curationStatus: AuditSummary['curationStatus']
} {
  const { curationStatus, progressRatio } = getMockCurationProgress()

  if (progressRatio >= 1) {
    return { entries: MOCK_AUDIT_ENTRIES, curationStatus }
  }

  // Reveal records in D6 pipeline order: movies/reviews first (oldest), LLM inferences last (newest)
  const chronological = [...MOCK_AUDIT_ENTRIES].reverse()
  const visibleCount = Math.floor(chronological.length * progressRatio)
  const revealed = chronological.slice(0, visibleCount).reverse()

  return {
    entries: revealed,
    curationStatus: visibleCount === 0 && curationStatus === 'running' ? 'running' : curationStatus,
  }
}

export function getMockAuditSummary(): AuditSummary {
  const { entries, curationStatus } = getVisibleMockAuditEntries()
  const counts = createEmptyAuditCounts()
  for (const entry of entries) {
    counts[entry.anomalyType] += 1
  }

  return {
    runId: entries.length > 0 || curationStatus === 'running' ? 'run_20261204_001' : null,
    curationStatus,
    totalRecords: entries.length,
    byType: counts,
    updatedAt: entries[0]?.createdAt ?? new Date().toISOString(),
  }
}

export function queryMockAuditEntries(
  params: AuditEntriesQueryParams = {},
): PaginatedResponse<AuditEntry> {
  const { entries } = getVisibleMockAuditEntries()
  const page = Math.max(1, Math.floor(params.page ?? 1))
  const limit = Math.max(1, Math.floor(params.limit ?? 8))
  const filterType = params.type || ''

  const filtered = filterType
    ? entries.filter((entry) => entry.anomalyType === filterType)
    : entries

  const total = filtered.length
  const totalPages = total === 0 ? 0 : Math.ceil(total / limit)
  const start = (page - 1) * limit
  const items = filtered.slice(start, start + limit)

  return {
    items,
    page,
    limit,
    total,
    totalPages,
    hasNextPage: page < totalPages,
    hasPrevPage: page > 1 && totalPages > 0,
  }
}
