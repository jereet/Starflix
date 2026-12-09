import { createContext, useContext } from 'react'

/** Funcionalidades que el backend puede bloquear con `423` hasta estar operativas. */
export type BlockableFeature = 'recommendations' | 'interactions'

/**
 * Estado del aviso superior de cada funcionalidad durante la vida de la página:
 * - `idle`: nunca se recibió un `423`; la sección se comporta normalmente.
 * - `waiting`: se recibió un `423`; la sección queda bloqueada y se muestra el aviso de espera.
 * - `available`: el backend avisó (SSE o detector silencioso) que ya está lista; se pide recargar.
 * - `dismissed`: el usuario cerró el aviso de disponible. La sección sigue bloqueada hasta recargar.
 */
export type FeatureNoticeStatus = 'idle' | 'waiting' | 'available' | 'dismissed'

export type FeatureProbe = (signal: AbortSignal) => Promise<unknown>

export interface BlockedReport {
  /** Reintento silencioso del endpoint que respondió `423` (no debe tocar el caché que pinta la sección). */
  probe: FeatureProbe
  /** Segundos indicados por `Retry-After` (por defecto 10). */
  retryAfterSeconds?: number
}

export const FEATURE_NOTICE_TEXTS: Record<
  BlockableFeature,
  { waiting: string; available: string }
> = {
  recommendations: {
    waiting:
      'Se está trabajando en las recomendaciones, recibirás una notificación cuando estén disponibles.',
    available:
      'Recomendaciones disponibles: recargá la página para recibir recomendaciones de películas.',
  },
  interactions: {
    waiting:
      'Se está trabajando en la habilitación de las interacciones, recibirás una notificación cuando estén disponibles.',
    available:
      'Interacciones disponibles: recargá la página para poder dejar reseñas y valoraciones en las películas',
  },
}

/** Nombres de los eventos SSE de `GET /api/events` que habilitan el aviso de disponible. */
export const FEATURE_SSE_EVENTS: Record<BlockableFeature, string> = {
  recommendations: 'recommendations.available',
  interactions: 'interactions.available',
}

export interface NotificationsContextValue {
  statuses: Record<BlockableFeature, FeatureNoticeStatus>
  /** `true` desde el primer `423` de la funcionalidad hasta que el usuario recarga la página. */
  isBlocked: (feature: BlockableFeature) => boolean
  /** Registra un `423`: activa el aviso de espera y el detector silencioso. */
  reportBlocked: (feature: BlockableFeature, report: BlockedReport) => void
  /** Cierra el aviso de disponible (la sección no se habilita hasta recargar). */
  dismiss: (feature: BlockableFeature) => void
}

export const NotificationsContext = createContext<NotificationsContextValue | null>(null)

export function useNotifications(): NotificationsContextValue {
  const context = useContext(NotificationsContext)
  if (!context) {
    throw new Error('useNotifications debe utilizarse dentro de un NotificationsProvider.')
  }
  return context
}
