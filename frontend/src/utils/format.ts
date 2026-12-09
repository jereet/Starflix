/** Fecha corta de una reseña (p. ej. "08 dic 2026"); si no es una fecha válida, la devuelve tal cual. */
export function formatReviewDate(isoDate: string): string {
  const parsed = new Date(isoDate)
  if (Number.isNaN(parsed.getTime())) return isoDate
  return new Intl.DateTimeFormat('es-AR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(parsed)
}

/** Número de página desde un parámetro de la URL; cualquier valor inválido equivale a 1. */
export function parsePageParam(raw: string | null): number {
  if (!raw) return 1
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1
}
