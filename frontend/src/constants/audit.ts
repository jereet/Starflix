import type { AuditAnomalyMeta, AuditAnomalyType, AuditEntryStatus } from '../types/audit'

export const AUDIT_ANOMALY_META: AuditAnomalyMeta[] = [
  { type: 'duplicate_movie', label: 'Películas duplicadas en cuarentena', shortLabel: 'Duplicadas' },
  {
    type: 'duplicate_movie_review',
    label: 'Reseñas reasignadas a la película canónica',
    shortLabel: 'Reasignadas',
  },
  { type: 'invalid_year', label: 'Años normalizados', shortLabel: 'Años' },
  { type: 'invalid_runtime', label: 'Duraciones corregidas', shortLabel: 'Duraciones' },
  { type: 'invalid_genres', label: 'Géneros corregidos', shortLabel: 'Géneros' },
  { type: 'invalid_imdb_rating', label: 'Ratings IMDb ajustados', shortLabel: 'IMDb' },
  { type: 'title_whitespace', label: 'Títulos limpiados', shortLabel: 'Títulos' },
  {
    type: 'spam_review',
    label: 'Reseñas con comentario basura eliminadas',
    shortLabel: 'Spam',
  },
  {
    type: 'invalid_review_user',
    label: 'Reseñas con usuario inválido eliminadas',
    shortLabel: 'Usuario inválido',
  },
  {
    type: 'invalid_review_rating',
    label: 'Calificaciones de reseñas convertidas o anuladas',
    shortLabel: 'Calificaciones',
  },
  { type: 'invalid_date', label: 'Reseñas con fecha inválida', shortLabel: 'Fechas' },
  { type: 'orphan_review', label: 'Reseñas huérfanas eliminadas', shortLabel: 'Huérfanas' },
  { type: 'duplicate_vote', label: 'Votos duplicados consolidados', shortLabel: 'Votos dup.' },
  { type: 'llm_rating_inference', label: 'Ratings inferidos por LLM', shortLabel: 'Inferencia LLM' },
]

/** Etiquetas de la acción aplicada a cada registro, para el desglose de las métricas. */
export const AUDIT_STATUS_LABELS: Record<AuditEntryStatus, string> = {
  fixed: 'corregidas',
  removed: 'eliminadas',
  quarantined: 'en cuarentena',
  inferred: 'inferidas',
  pending: 'pendientes',
}

/** Acción aplicada a un registro individual, para el detalle de la tabla y las tarjetas. */
export const AUDIT_ENTRY_STATUS_LABELS: Record<AuditEntryStatus, string> = {
  fixed: 'Corregido',
  removed: 'Eliminado',
  quarantined: 'En cuarentena',
  inferred: 'Inferido',
  pending: 'Pendiente',
}

/** Orden estable del desglose por acción. */
export const AUDIT_STATUS_ORDER: AuditEntryStatus[] = [
  'fixed',
  'inferred',
  'quarantined',
  'removed',
  'pending',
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
    invalid_review_user: 0,
    invalid_review_rating: 0,
    duplicate_movie_review: 0,
    invalid_date: 0,
    orphan_review: 0,
    duplicate_vote: 0,
    llm_rating_inference: 0,
  }
}
