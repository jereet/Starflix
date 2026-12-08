import type { AuditAnomalyMeta, AuditAnomalyType } from '../types/audit'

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
