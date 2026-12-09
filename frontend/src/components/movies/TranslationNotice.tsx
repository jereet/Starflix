import type React from 'react'
import { Languages } from 'lucide-react'
import { TRANSLATION_LANGUAGES, type TranslationLanguage } from '../../constants/languages'

export interface TranslationNoticeProps {
  language: TranslationLanguage
  isTranslating: boolean
  /** Sujeto de la leyenda, p. ej. “Sinopsis traducida” o “Reseñas traducidas”. */
  subject: string
  onShowOriginal: () => void
}

/** Leyenda de contenido traducido por IA con acción fantasma “Ver original”. */
export const TranslationNotice: React.FC<TranslationNoticeProps> = ({
  language,
  isTranslating,
  subject,
  onShowOriginal,
}) => {
  const { toLabel } = TRANSLATION_LANGUAGES[language]
  return (
    <div className="flex flex-wrap items-center gap-x-2 min-h-11 font-metadata text-xs text-starflix-text-secondary">
      <Languages className="w-3.5 h-3.5 text-starflix-accent shrink-0" aria-hidden="true" />
      <p aria-live="polite">
        {isTranslating ? `Traduciendo ${toLabel}…` : `${subject} ${toLabel} por IA`}
      </p>
      <span aria-hidden="true">·</span>
      <button
        type="button"
        onClick={onShowOriginal}
        className="min-h-11 text-xs font-semibold text-starflix-text-secondary hover:text-starflix-text underline underline-offset-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded cursor-pointer"
      >
        Ver original
      </button>
    </div>
  )
}
