import type React from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { API_BASE_URL, DEFAULT_RETRY_AFTER_SECONDS } from '../api/client'
import {
  FEATURE_SSE_EVENTS,
  NotificationsContext,
  type BlockableFeature,
  type BlockedReport,
  type FeatureNoticeStatus,
  type NotificationsContextValue,
} from './notificationsContext'
import { RecoveryDetector } from './recoveryDetector'

const MIN_RETRY_DELAY_MS = 1_000

function defaultRetryDelayMs(retryAfterSeconds: number): number {
  return Math.max(MIN_RETRY_DELAY_MS, retryAfterSeconds * 1_000)
}

const INITIAL_STATUSES: Record<BlockableFeature, FeatureNoticeStatus> = {
  recommendations: 'idle',
  interactions: 'idle',
}

export interface NotificationsProviderProps {
  children: React.ReactNode
  /** Permite acortar la espera del detector silencioso en tests (por defecto `Retry-After` en ms, mínimo 1 s). */
  retryDelayMs?: (retryAfterSeconds: number) => number
}

export const NotificationsProvider: React.FC<NotificationsProviderProps> = ({
  children,
  retryDelayMs = defaultRetryDelayMs,
}) => {
  const [statuses, setStatuses] =
    useState<Record<BlockableFeature, FeatureNoticeStatus>>(INITIAL_STATUSES)
  const statusesRef = useRef(statuses)
  const detectorRef = useRef<RecoveryDetector | null>(null)
  const retryDelayRef = useRef(retryDelayMs)

  useEffect(() => {
    statusesRef.current = statuses
  }, [statuses])

  useEffect(() => {
    retryDelayRef.current = retryDelayMs
  }, [retryDelayMs])

  const markAvailable = useCallback((feature: BlockableFeature) => {
    detectorRef.current?.stop(feature)
    setStatuses((prev) =>
      prev[feature] === 'waiting' ? { ...prev, [feature]: 'available' } : prev,
    )
  }, [])

  const getDetector = useCallback((): RecoveryDetector => {
    if (!detectorRef.current) {
      detectorRef.current = new RecoveryDetector(markAvailable, (seconds) =>
        retryDelayRef.current(seconds),
      )
    }
    return detectorRef.current
  }, [markAvailable])

  useEffect(() => {
    return () => {
      detectorRef.current?.stopAll()
      detectorRef.current = null
    }
  }, [])

  const reportBlocked = useCallback(
    (feature: BlockableFeature, report: BlockedReport) => {
      const current = statusesRef.current[feature]
      if (current === 'available' || current === 'dismissed') return

      if (current === 'idle') {
        statusesRef.current = { ...statusesRef.current, [feature]: 'waiting' }
        setStatuses((prev) =>
          prev[feature] === 'idle' ? { ...prev, [feature]: 'waiting' } : prev,
        )
      }

      getDetector().start(
        feature,
        report.probe,
        report.retryAfterSeconds ?? DEFAULT_RETRY_AFTER_SECONDS,
      )
    },
    [getDetector],
  )

  const dismiss = useCallback((feature: BlockableFeature) => {
    setStatuses((prev) =>
      prev[feature] === 'available' ? { ...prev, [feature]: 'dismissed' } : prev,
    )
  }, [])

  // Una sola conexión SSE para toda la app, abierta solo mientras haya alguna espera activa.
  const hasWaiting =
    statuses.recommendations === 'waiting' || statuses.interactions === 'waiting'

  useEffect(() => {
    if (!hasWaiting || typeof EventSource === 'undefined') return

    const source = new EventSource(`${API_BASE_URL}/events`)
    const listeners = (Object.keys(FEATURE_SSE_EVENTS) as BlockableFeature[]).map(
      (feature) => {
        const listener = () => markAvailable(feature)
        source.addEventListener(FEATURE_SSE_EVENTS[feature], listener)
        return [FEATURE_SSE_EVENTS[feature], listener] as const
      },
    )

    return () => {
      for (const [eventName, listener] of listeners) {
        source.removeEventListener(eventName, listener)
      }
      source.close()
    }
  }, [hasWaiting, markAvailable])

  const isBlocked = useCallback(
    (feature: BlockableFeature) => statuses[feature] !== 'idle',
    [statuses],
  )

  const value = useMemo<NotificationsContextValue>(
    () => ({ statuses, isBlocked, reportBlocked, dismiss }),
    [statuses, isBlocked, reportBlocked, dismiss],
  )

  return <NotificationsContext.Provider value={value}>{children}</NotificationsContext.Provider>
}
