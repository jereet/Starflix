import { apiFetch } from './client'
import type { TranslateBatchRequest, TranslateBatchResponse } from '../types/ai'

/**
 * Traduce un lote de textos con `POST /api/ai/translate` (`texts`). La respuesta mantiene el
 * orden 1:1 con `texts`. Errores: `400 BAD_USER_INPUT`, `503 LLM_UNAVAILABLE` (ai-service) y
 * `503 UPSTREAM_UNAVAILABLE` (el Gateway no obtuvo respuesta, p. ej. timeout de 30 s).
 */
export async function translateTexts(
  request: TranslateBatchRequest,
  signal?: AbortSignal,
): Promise<string[]> {
  const response = await apiFetch<TranslateBatchResponse>('/ai/translate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(request),
    signal,
  })

  const translations = response.translations ?? []
  if (translations.length !== request.texts.length) {
    throw new Error('La traducción recibida no coincide con los textos enviados.')
  }
  return translations.map((item) => item.translatedText)
}
