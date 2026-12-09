import type { TranslationLanguage } from '../constants/languages'

export type TranslationContentType = 'synopsis' | 'review' | 'generic'

/** Cuerpo de `POST /api/ai/translate` en modo lote (`texts`). */
export interface TranslateBatchRequest {
  texts: string[]
  targetLanguage: TranslationLanguage
  contentType?: TranslationContentType
  movieTitle?: string
  preserveTitle?: boolean
}

export interface TranslatedItem {
  translatedText: string
  cached: boolean
}

/** Respuesta `200` de `POST /api/ai/translate` en modo lote (orden 1:1 con `texts`). */
export interface TranslateBatchResponse {
  translations: TranslatedItem[]
  targetLanguage: string
  cachedCount: number
  model: string
}
