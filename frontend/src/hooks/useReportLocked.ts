import { useEffect, useRef } from 'react'
import { isLockedError } from '../api/client'
import {
  useNotifications,
  type BlockableFeature,
  type FeatureProbe,
} from '../context/notificationsContext'

/**
 * Cuando `error` es un `423`, activa el aviso de espera de `feature` y registra `probe`
 * como reintento silencioso. La sección que lo invoca debe quedar oculta o deshabilitada.
 */
export function useReportLocked(
  feature: BlockableFeature,
  error: unknown,
  probe: FeatureProbe,
): void {
  const { reportBlocked } = useNotifications()
  const probeRef = useRef(probe)

  useEffect(() => {
    probeRef.current = probe
  }, [probe])

  useEffect(() => {
    if (!isLockedError(error)) return
    reportBlocked(feature, {
      probe: (signal) => probeRef.current(signal),
      retryAfterSeconds: error.retryAfterSeconds,
    })
  }, [error, feature, reportBlocked])
}
