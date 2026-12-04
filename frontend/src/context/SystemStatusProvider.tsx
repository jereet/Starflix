import type React from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { fetchSystemStatus } from '../api/system'
import type { SystemFeatures, SystemLifecycleState } from '../types/system'
import {
  getDisabledReasons,
  SYSTEM_STATUS_POLL_INTERVAL_MS,
  SystemStatusContext,
  type SystemStatusContextValue,
} from './systemStatusContext'

export interface SystemStatusProviderProps {
  children: React.ReactNode
  pollIntervalMs?: number
}

export const SystemStatusProvider: React.FC<SystemStatusProviderProps> = ({
  children,
  pollIntervalMs = SYSTEM_STATUS_POLL_INTERVAL_MS,
}) => {
  const queryClient = useQueryClient()
  const [hasSeenPending, setHasSeenPending] = useState(false)
  const [readyNoticeDismissed, setReadyNoticeDismissed] = useState(false)
  const prevStateRef = useRef<SystemLifecycleState | null>(null)

  const statusQuery = useQuery({
    queryKey: ['system-status'],
    queryFn: async ({ signal }) => {
      const next = await fetchSystemStatus(signal)
      if (next.state !== 'ready') {
        setHasSeenPending(true)
        setReadyNoticeDismissed(false)
      }
      return next
    },
    staleTime: 0,
    refetchInterval: (query) => {
      const currentState = query.state.data?.state
      if (!currentState || currentState === 'ready') {
        return false
      }
      return pollIntervalMs
    },
  })

  const state: SystemLifecycleState = statusQuery.data?.state ?? 'ready'

  useEffect(() => {
    const previous = prevStateRef.current
    const current = statusQuery.data?.state ?? null
    prevStateRef.current = current

    if (previous === 'curating' && current && current !== 'curating') {
      void queryClient.invalidateQueries({ queryKey: ['audit'] })
    }

    if (previous && previous !== 'ready' && current === 'ready') {
      void queryClient.invalidateQueries({ queryKey: ['recommendations'] })
      void queryClient.invalidateQueries({ queryKey: ['movie-similar'] })
      void queryClient.invalidateQueries({ queryKey: ['audit'] })
    }
  }, [statusQuery.data?.state, queryClient])

  const dismissReadyNotice = useCallback(() => {
    setReadyNoticeDismissed(true)
  }, [])

  const refetch = useCallback(() => {
    void statusQuery.refetch()
  }, [statusQuery])

  const features: SystemFeatures = useMemo(() => {
    if (statusQuery.data?.features) {
      return statusQuery.data.features
    }
    if (statusQuery.isPending) {
      return { catalog: true, recommendations: false, interactions: false }
    }
    return { catalog: true, recommendations: true, interactions: true }
  }, [statusQuery.data?.features, statusQuery.isPending])

  const isReady = state === 'ready' && !statusQuery.isPending
  const justBecameReady = isReady && hasSeenPending && !readyNoticeDismissed

  const value = useMemo<SystemStatusContextValue>(
    () => ({
      status: statusQuery.data ?? null,
      state,
      features,
      isPending: statusQuery.isPending,
      isError: statusQuery.isError,
      isReady,
      justBecameReady,
      dismissReadyNotice,
      disabledReasons: getDisabledReasons(state),
      refetch,
    }),
    [
      statusQuery.data,
      statusQuery.isPending,
      statusQuery.isError,
      state,
      features,
      isReady,
      justBecameReady,
      dismissReadyNotice,
      refetch,
    ],
  )

  return (
    <SystemStatusContext.Provider value={value}>
      {children}
    </SystemStatusContext.Provider>
  )
}
