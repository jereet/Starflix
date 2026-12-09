import type React from 'react'
import { useCallback, useMemo, useRef, useState } from 'react'
import {
  DEFAULT_TOAST_DURATION_MS,
  ToastContext,
  type Toast,
  type ToastContextValue,
  type ToastOptions,
} from './toastContext'
import { ToastViewport } from '../components/ui/ToastViewport'

/** Sistema mínimo de toasts: estado en memoria + contenedor fijo con `aria-live`. */
export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<Toast[]>([])
  const sequenceRef = useRef(0)

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((toast) => toast.id !== id))
  }, [])

  const showToast = useCallback((options: ToastOptions) => {
    sequenceRef.current += 1
    const id = options.id ?? `toast-${sequenceRef.current}`
    const toast: Toast = {
      id,
      message: options.message,
      variant: options.variant ?? 'info',
      durationMs:
        options.durationMs === undefined ? DEFAULT_TOAST_DURATION_MS : options.durationMs,
    }
    setToasts((prev) => [...prev.filter((item) => item.id !== id), toast])
    return id
  }, [])

  const value = useMemo<ToastContextValue>(
    () => ({ toasts, showToast, dismissToast }),
    [toasts, showToast, dismissToast],
  )

  return (
    <ToastContext.Provider value={value}>
      {children}
      <ToastViewport toasts={toasts} onDismiss={dismissToast} />
    </ToastContext.Provider>
  )
}
