/** Idiomas destino soportados por `POST /api/ai/translate` (`AI_SUPPORTED_LANGUAGES`). */
export type TranslationLanguage = 'es' | 'en' | 'pt' | 'fr' | 'de' | 'it'

/** Selección del desplegable de la ficha: texto original o un idioma destino. */
export type TranslationSelection = 'original' | TranslationLanguage

export const ORIGINAL_SELECTION = 'original' as const

export interface TranslationLanguageOption {
  value: TranslationSelection
  label: string
}

/** Nombre del idioma y su forma con preposición para las leyendas (“al español”). */
export const TRANSLATION_LANGUAGES: Record<
  TranslationLanguage,
  { label: string; toLabel: string }
> = {
  es: { label: 'Español', toLabel: 'al español' },
  en: { label: 'Inglés', toLabel: 'al inglés' },
  pt: { label: 'Portugués', toLabel: 'al portugués' },
  fr: { label: 'Francés', toLabel: 'al francés' },
  de: { label: 'Alemán', toLabel: 'al alemán' },
  it: { label: 'Italiano', toLabel: 'al italiano' },
}

export const TRANSLATION_OPTIONS: TranslationLanguageOption[] = [
  { value: ORIGINAL_SELECTION, label: 'Original' },
  ...(Object.keys(TRANSLATION_LANGUAGES) as TranslationLanguage[]).map((code) => ({
    value: code,
    label: TRANSLATION_LANGUAGES[code].label,
  })),
]
