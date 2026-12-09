import { ApiRequestError } from '../api/client'

export const TRANSLATION_TIMEOUT_MESSAGE =
  'La traducción tardó demasiado. Probá de nuevo en unos segundos.'
export const TRANSLATION_UNAVAILABLE_MESSAGE =
  'El servicio de traducción no está disponible en este momento.'
export const TRANSLATION_GENERIC_MESSAGE =
  'No pudimos traducir el contenido. Se muestra el texto original.'

/**
 * Mensaje del toast ante un error de `POST /api/ai/translate`:
 * - `503 UPSTREAM_UNAVAILABLE` (el Gateway cortó a los 30 s o no llegó al ai-service), `504`
 *   (proxy intermedio) o error de red → “tardó demasiado”.
 * - `503` del ai-service (`LLM_UNAVAILABLE`, `REPOSITORY_UNAVAILABLE`, …) → “no está disponible”.
 * - Cualquier otro (`400 BAD_USER_INPUT`, `500`, respuesta inválida) → genérico.
 */
export function translationErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError) {
    if (error.status === 504 || (error.status === 503 && error.code === 'UPSTREAM_UNAVAILABLE')) {
      return TRANSLATION_TIMEOUT_MESSAGE
    }
    if (error.status === 503) return TRANSLATION_UNAVAILABLE_MESSAGE
    return TRANSLATION_GENERIC_MESSAGE
  }
  if (error instanceof TypeError) return TRANSLATION_TIMEOUT_MESSAGE
  return TRANSLATION_GENERIC_MESSAGE
}
