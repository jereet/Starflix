export type AuditAnomalyType =
  | 'duplicate_movie'
  | 'invalid_year'
  | 'invalid_runtime'
  | 'invalid_genres'
  | 'invalid_imdb_rating'
  | 'title_whitespace'
  | 'spam_review'
  | 'invalid_review_user'
  | 'invalid_review_rating'
  | 'duplicate_movie_review'
  | 'invalid_date'
  | 'orphan_review'
  | 'duplicate_vote'
  | 'llm_rating_inference'

export interface AuditLlmDetails {
  model: string
  justification: string
  confidence: number | null
  sourceComment?: string | null
}

export interface AuditEntry {
  id: string
  runId: string
  anomalyType: AuditAnomalyType
  collection: 'movies' | 'reviews'
  documentId: string
  documentLabel?: string | null
  field: string
  before: unknown
  after: unknown
  reason: string
  llm?: AuditLlmDetails | null
  status: AuditEntryStatus
  createdAt: string
}

export type AuditEntryStatus = 'fixed' | 'quarantined' | 'removed' | 'inferred' | 'pending'

/** Cantidad de registros por acción aplicada (`fixed`, `removed`, ...) dentro de un tipo. */
export type AuditStatusCounts = Partial<Record<AuditEntryStatus, number>>

export interface AuditSummary {
  runId: string | null
  curationStatus: 'pending' | 'running' | 'done' | 'degraded'
  totalRecords: number
  byType: Record<AuditAnomalyType, number>
  /** Desglose por acción de cada tipo; permite distinguir corregidos de eliminados. */
  byTypeAndStatus?: Partial<Record<AuditAnomalyType, AuditStatusCounts>>
  updatedAt: string | null
}

export interface AuditEntriesQueryParams {
  type?: AuditAnomalyType | ''
  page?: number
  limit?: number
}

export interface AuditAnomalyMeta {
  type: AuditAnomalyType
  label: string
  shortLabel: string
}
