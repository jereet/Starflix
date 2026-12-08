import type React from 'react'
import { CheckCircle2, RotateCcw, X } from 'lucide-react'
import {
  FEATURE_NOTICE_TEXTS,
  useNotifications,
  type BlockableFeature,
} from '../../context/notificationsContext'
import { reloadPage } from '../../utils/reload'

const FEATURE_ORDER: BlockableFeature[] = ['recommendations', 'interactions']

const CLOSE_LABELS: Record<BlockableFeature, string> = {
  recommendations: 'Cerrar aviso de recomendaciones disponibles',
  interactions: 'Cerrar aviso de interacciones disponibles',
}

/**
 * Avisos superiores de la página. Solo informan: no habilitan ni muestran secciones.
 * El aviso de "disponible" reemplaza al de espera de la misma funcionalidad. Todo aviso de
 * "disponible" ofrece "Recargar", salvo que haya dos a la vez: como una recarga habilita
 * ambas funcionalidades, el botón aparece una sola vez, en el último aviso de la lista.
 */
export const TopNotices: React.FC = () => {
  const { statuses, dismiss } = useNotifications()

  const visible = FEATURE_ORDER.filter(
    (feature) => statuses[feature] === 'waiting' || statuses[feature] === 'available',
  )
  // Recargar habilita todo a la vez: un solo botón, en el último aviso de "disponible" visible.
  const reloadFeature = visible.filter((feature) => statuses[feature] === 'available').at(-1)

  return (
    <div role="status" aria-live="polite" aria-label="Avisos del sistema">
      {visible.length > 0 && (
        <ul className="w-full bg-starflix-surface border-b border-starflix-border divide-y divide-starflix-muted/30">
          {visible.map((feature) => {
            const isAvailable = statuses[feature] === 'available'
            const text = isAvailable
              ? FEATURE_NOTICE_TEXTS[feature].available
              : FEATURE_NOTICE_TEXTS[feature].waiting

            return (
              <li
                key={feature}
                data-testid={`notice-${feature}`}
                className="starflix-container py-3 flex items-start sm:items-center justify-between gap-4"
              >
                <div className="flex items-start sm:items-center gap-3 min-w-0">
                  {isAvailable ? (
                    <CheckCircle2
                      className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5 sm:mt-0"
                      aria-hidden="true"
                    />
                  ) : (
                    <span
                      aria-hidden="true"
                      className="w-2.5 h-2.5 rounded-full bg-amber-400 animate-pulse motion-reduce:animate-none shrink-0 mt-1.5 sm:mt-0"
                    />
                  )}
                  <p className="text-xs sm:text-sm text-starflix-text-secondary leading-snug">
                    {text}
                  </p>
                </div>

                {isAvailable && (
                  <div className="flex items-center gap-2 shrink-0">
                    {feature === reloadFeature && (
                      <button
                        type="button"
                        onClick={reloadPage}
                        className="min-h-9 px-3 rounded-md bg-starflix-accent text-starflix-text text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-starflix-accent/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer"
                      >
                        <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                        <span>Recargar</span>
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => dismiss(feature)}
                      aria-label={CLOSE_LABELS[feature]}
                      className="min-w-11 min-h-11 -my-2 -mr-2 inline-flex items-center justify-center rounded-lg text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer"
                    >
                      <X className="w-4 h-4" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
