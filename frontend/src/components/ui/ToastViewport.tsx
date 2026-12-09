import type React from 'react'
import { useEffect, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import type { Toast, ToastVariant } from '../../context/toastContext'

const VARIANT_ICONS: Record<ToastVariant, React.ReactNode> = {
  error: <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0" aria-hidden="true" />,
  info: <Info className="w-5 h-5 text-starflix-accent shrink-0" aria-hidden="true" />,
  success: <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" aria-hidden="true" />,
}

interface ToastItemProps {
  toast: Toast
  onDismiss: (id: string) => void
}

const ToastItem: React.FC<ToastItemProps> = ({ toast, onDismiss }) => {
  const [paused, setPaused] = useState(false)
  const remainingRef = useRef(toast.durationMs)

  // Reinicia la cuenta si el toast se reemplaza (mismo id, mensaje nuevo).
  useEffect(() => {
    remainingRef.current = toast.durationMs
  }, [toast])

  // Auto-cierre; se pausa mientras el puntero o el foco están sobre el toast.
  useEffect(() => {
    const remaining = remainingRef.current
    if (paused || remaining === null) return
    const startedAt = Date.now()
    const timer = window.setTimeout(() => onDismiss(toast.id), remaining)
    return () => {
      window.clearTimeout(timer)
      remainingRef.current = Math.max(0, remaining - (Date.now() - startedAt))
    }
  }, [paused, toast, onDismiss])

  return (
    <li
      data-testid="toast"
      data-variant={toast.variant}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}
      className="pointer-events-auto w-full sm:w-96 rounded-xl bg-starflix-bg border border-starflix-border shadow-lg pl-4 pr-2 py-2 flex items-center gap-3"
    >
      {VARIANT_ICONS[toast.variant]}
      <p className="flex-1 min-w-0 py-1.5 text-sm text-starflix-text leading-snug">
        {toast.message}
      </p>
      <button
        type="button"
        onClick={() => onDismiss(toast.id)}
        aria-label="Cerrar notificación"
        className="min-w-11 min-h-11 inline-flex items-center justify-center rounded-lg text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer shrink-0"
      >
        <X className="w-4 h-4" aria-hidden="true" />
      </button>
    </li>
  )
}

export interface ToastViewportProps {
  toasts: Toast[]
  onDismiss: (id: string) => void
}

/**
 * Contenedor fijo de toasts: abajo centrado en mobile y abajo a la derecha desde `sm`.
 * La región `role="status"` existe siempre para que los lectores anuncien cada toast nuevo.
 */
export const ToastViewport: React.FC<ToastViewportProps> = ({ toasts, onDismiss }) => (
  <div
    role="status"
    aria-live="polite"
    aria-label="Notificaciones"
    className="fixed z-50 inset-x-4 bottom-[max(1rem,env(safe-area-inset-bottom))] sm:inset-x-auto sm:right-6 sm:bottom-6 pointer-events-none"
  >
    {toasts.length > 0 && (
      <ul className="flex flex-col items-center sm:items-end gap-3">
        {toasts.map((toast) => (
          <ToastItem key={toast.id} toast={toast} onDismiss={onDismiss} />
        ))}
      </ul>
    )}
  </div>
)
