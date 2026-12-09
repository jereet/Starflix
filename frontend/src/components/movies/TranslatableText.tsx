import type React from 'react'
import type { TranslationSelection } from '../../constants/languages'

export interface TranslatableTextProps {
  original: string
  translated?: string | null
  isTranslating?: boolean
  language: TranslationSelection
  className?: string
}

/**
 * Párrafo que muestra la traducción si existe o el original. Mientras traduce conserva el
 * original atenuado con pulso (skeleton sobre el propio texto) para no saltar de layout.
 */
export const TranslatableText: React.FC<TranslatableTextProps> = ({
  original,
  translated,
  isTranslating = false,
  language,
  className = '',
}) => {
  const showTranslation = Boolean(translated) && language !== 'original'
  return (
    <p
      lang={showTranslation ? language : undefined}
      aria-busy={isTranslating || undefined}
      className={`${className} transition-opacity motion-reduce:transition-none ${
        isTranslating ? 'opacity-50 animate-pulse motion-reduce:animate-none' : ''
      }`}
    >
      {showTranslation ? translated : original}
    </p>
  )
}
