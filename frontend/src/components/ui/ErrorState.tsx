import type React from 'react'
import { AlertTriangle, RotateCcw } from 'lucide-react'

export interface ErrorStateProps {
  title?: string
  message?: string
  onRetry?: () => void
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'No pudimos cargar el catálogo',
  message = 'Ocurrió un error al consultar las películas. Intentá nuevamente en unos segundos.',
  onRetry,
}) => (
  <div
    role="alert"
    className="rounded-xl bg-starflix-surface border border-starflix-border px-6 py-12 text-center flex flex-col items-center gap-4"
  >
    <AlertTriangle className="w-10 h-10 text-amber-400 stroke-[1.5]" aria-hidden="true" />
    <div className="max-w-md space-y-2">
      <h2 className="font-section-title text-starflix-text">{title}</h2>
      <p className="font-body text-sm text-starflix-text-secondary">{message}</p>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
      >
        <RotateCcw className="w-4 h-4" aria-hidden="true" />
        <span>Reintentar</span>
      </button>
    )}
  </div>
)
