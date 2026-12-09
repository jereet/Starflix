import { useEffect } from 'react'
import { isLockedError } from '../api/client'
import { fetchUserInteraction } from '../api/interactions'
import { fetchRecommendations } from '../api/recommendations'
import {
  useNotifications,
  type BlockableFeature,
  type FeatureProbe,
} from '../context/notificationsContext'

/**
 * Identificadores fijos con formato válido para sondear `GET /api/interactions`.
 * El Gateway valida el formato (ObjectId de 24 hex y `usr_XXXX`) antes de reenviar, y
 * `interaction-service` responde `423` antes de validar o consultar datos mientras no está
 * habilitado. Ya habilitado, la película inexistente devuelve `200 { review: null }`, sin
 * depender de que el usuario o la película existan en el catálogo.
 */
export const PROBE_MOVIE_ID = '000000000000000000000000'
export const PROBE_USER_ID = 'usr_0001'

/**
 * Sondas livianas de cada funcionalidad bloqueable. Recomendaciones usa
 * `GET /api/recommendations` sin `userId` (populares), que también responde `423`
 * mientras el índice se construye.
 */
export const FEATURE_AVAILABILITY_PROBES: Record<BlockableFeature, FeatureProbe> = {
  recommendations: (signal) => fetchRecommendations(null, signal),
  interactions: (signal) => fetchUserInteraction(PROBE_MOVIE_ID, PROBE_USER_ID, signal),
}

/**
 * Sonda global al montar la app: detecta si recomendaciones o interacciones están
 * bloqueadas (`423`) sin importar la página visitada. Ante un `423` registra la espera con
 * `reportBlocked` (mismo aviso, detector silencioso y SSE que las secciones). Una respuesta
 * `2xx` o un error de red/HTTP distinto de `423` no hace nada.
 */
export function useFeatureAvailabilityProbe(): void {
  const { reportBlocked } = useNotifications()

  useEffect(() => {
    const controller = new AbortController()

    for (const feature of Object.keys(FEATURE_AVAILABILITY_PROBES) as BlockableFeature[]) {
      const probe = FEATURE_AVAILABILITY_PROBES[feature]
      probe(controller.signal).catch((error: unknown) => {
        if (controller.signal.aborted || !isLockedError(error)) return
        reportBlocked(feature, { probe, retryAfterSeconds: error.retryAfterSeconds })
      })
    }

    return () => controller.abort()
  }, [reportBlocked])
}
