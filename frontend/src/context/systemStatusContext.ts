import { createContext, useContext } from 'react'
import type {
  SystemFeatures,
  SystemLifecycleState,
  SystemStatus,
} from '../types/system'

export const SYSTEM_STATUS_POLL_INTERVAL_MS = 2_000

export interface SystemDisabledReasons {
  interactions: string
  recommendations: string
}

export interface SystemStatusContextValue {
  status: SystemStatus | null
  state: SystemLifecycleState
  features: SystemFeatures
  isPending: boolean
  isError: boolean
  isReady: boolean
  justBecameReady: boolean
  dismissReadyNotice: () => void
  disabledReasons: SystemDisabledReasons
  refetch: () => void
}

export function getDisabledReasons(state: SystemLifecycleState): SystemDisabledReasons {
  switch (state) {
    case 'curating':
      return {
        interactions:
          'La emisión de reseñas está pausada mientras el catálogo completa la curación inicial.',
        recommendations:
          'Las recomendaciones se habilitarán automáticamente cuando finalicen la curación y la indexación.',
      }
    case 'curated':
    case 'indexing':
      return {
        interactions:
          'La emisión de reseñas se habilitará en instantes al completar la inicialización del sistema.',
        recommendations:
          'El motor de recomendaciones está indexando el catálogo curado. Se habilitará automáticamente sin recargar.',
      }
    case 'degraded':
      return {
        interactions:
          'El sistema se encuentra en modo degradado; la emisión de reseñas está temporalmente pausada.',
        recommendations:
          'Las recomendaciones no están disponibles temporalmente mientras el sistema opera en modo degradado.',
      }
    case 'ready':
    default:
      return {
        interactions: '',
        recommendations: '',
      }
  }
}

const DEFAULT_CONTEXT_VALUE: SystemStatusContextValue = {
  status: null,
  state: 'ready',
  features: { catalog: true, recommendations: true, interactions: true },
  isPending: false,
  isError: false,
  isReady: true,
  justBecameReady: false,
  dismissReadyNotice: () => {},
  disabledReasons: getDisabledReasons('ready'),
  refetch: () => {},
}

export const SystemStatusContext =
  createContext<SystemStatusContextValue>(DEFAULT_CONTEXT_VALUE)

export function useSystemStatus(): SystemStatusContextValue {
  return useContext(SystemStatusContext)
}
