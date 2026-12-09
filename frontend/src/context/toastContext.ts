import { createContext, useContext } from 'react'

export type ToastVariant = 'error' | 'info' | 'success'

/** Auto-cierre por defecto de los toasts (errores transitorios). */
export const DEFAULT_TOAST_DURATION_MS = 6_000

export interface ToastOptions {
  message: string
  variant?: ToastVariant
  /**
   * Identificador estable: un toast nuevo con el mismo `id` reemplaza al anterior en lugar de
   * apilarse (evita duplicados cuando varias consultas fallan por la misma causa).
   */
  id?: string
  /** Milisegundos hasta el cierre automático; `null` lo desactiva (solo cierre manual). */
  durationMs?: number | null
}

export interface Toast {
  id: string
  message: string
  variant: ToastVariant
  durationMs: number | null
}

export interface ToastContextValue {
  toasts: Toast[]
  showToast: (options: ToastOptions) => string
  dismissToast: (id: string) => void
}

export const ToastContext = createContext<ToastContextValue | null>(null)

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext)
  if (!context) {
    throw new Error('useToast debe utilizarse dentro de un ToastProvider.')
  }
  return context
}
