import type React from 'react'
import { AlertTriangle, CheckCircle2, RotateCcw, X } from 'lucide-react'
import { useSystemStatus } from '../../context/systemStatusContext'

export const StatusBanner: React.FC = () => {
  const {
    state,
    isPending,
    justBecameReady,
    dismissReadyNotice,
    refetch,
  } = useSystemStatus()

  const showInProgress = !isPending && (state === 'curating' || state === 'curated' || state === 'indexing')
  const showDegraded = !isPending && state === 'degraded'
  const showReadyConfirmation = !isPending && justBecameReady
  const isVisible = showInProgress || showDegraded || showReadyConfirmation

  const copy = (() => {
    if (state === 'curating') {
      return {
        title: 'Curación del catálogo en curso',
        detail:
          'Podés explorar películas y leer reseñas históricas; las recomendaciones y los nuevos votos se habilitarán automáticamente al finalizar.',
      }
    }
    if (state === 'curated' || state === 'indexing') {
      return {
        title: 'Catálogo curado · Preparando recomendaciones',
        detail:
          'El recomendador está indexando el catálogo. Las funciones pendientes se desbloquearán automáticamente sin recargar la página.',
      }
    }
    if (state === 'degraded') {
      return {
        title: 'Sistema en modo degradado',
        detail:
          'El catálogo sigue disponible en modo lectura, pero las recomendaciones y nuevos votos están temporalmente pausados.',
      }
    }
    if (justBecameReady) {
      return {
        title: 'Sistema operativo',
        detail:
          'La curación y la indexación finalizaron. Ya podés calificar películas y ver recomendaciones.',
      }
    }
    return null
  })()

  return (
    <div role="status" aria-live="polite" aria-atomic="true">
      {isVisible && copy && (
        <div className="w-full bg-starflix-surface border-b border-starflix-border">
          <div className="starflix-container py-3 flex items-start sm:items-center justify-between gap-4">
            <div className="flex items-start sm:items-center gap-3 min-w-0">
              {showReadyConfirmation ? (
                <div className="flex items-center gap-2 shrink-0 mt-0.5 sm:mt-0">
                  <span
                    aria-hidden="true"
                    className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse motion-reduce:animate-none"
                  />
                  <CheckCircle2
                    className="w-4 h-4 text-emerald-400"
                    aria-hidden="true"
                  />
                </div>
              ) : showDegraded ? (
                <AlertTriangle
                  className="w-4 h-4 text-amber-400 shrink-0 mt-0.5 sm:mt-0"
                  aria-hidden="true"
                />
              ) : (
                <span
                  aria-hidden="true"
                  className="w-2.5 h-2.5 rounded-full bg-amber-400 animate-pulse motion-reduce:animate-none shrink-0 mt-1.5 sm:mt-0"
                />
              )}

              <p className="text-xs sm:text-sm text-starflix-text-secondary leading-snug">
                <strong
                  className={`font-semibold ${
                    showReadyConfirmation ? 'text-emerald-400' : 'text-amber-400'
                  }`}
                >
                  {copy.title}:
                </strong>{' '}
                <span>{copy.detail}</span>
              </p>
            </div>

            {showDegraded && (
              <button
                type="button"
                onClick={refetch}
                className="min-h-9 px-3 rounded-md bg-starflix-bg border border-starflix-border text-xs font-semibold text-starflix-text inline-flex items-center gap-1.5 hover:border-starflix-accent transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent shrink-0 cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Reintentar</span>
              </button>
            )}

            {showReadyConfirmation && (
              <button
                type="button"
                onClick={dismissReadyNotice}
                aria-label="Cerrar aviso de sistema operativo"
                className="min-w-11 min-h-11 -my-2 -mr-2 inline-flex items-center justify-center rounded-lg text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent shrink-0 cursor-pointer"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
