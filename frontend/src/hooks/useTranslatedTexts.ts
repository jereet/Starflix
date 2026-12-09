import { useQuery } from '@tanstack/react-query'
import { translateTexts } from '../api/ai'
import type { TranslationSelection } from '../constants/languages'
import type { TranslationContentType } from '../types/ai'

export interface UseTranslatedTextsOptions {
  contentType: TranslationContentType
  movieTitle?: string
  /**
   * Se invoca una vez por pedido fallido (no ante cancelaciones). Se llama desde el propio
   * pedido para que el componente reaccione (toast, volver a "Original") sin efectos.
   */
  onError?: (error: unknown) => void
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

export interface TranslatedTextsResult {
  /** Textos traducidos alineados 1:1 con la entrada (`null` en vacíos o mientras no hay traducción). */
  translated: (string | null)[] | null
  isTranslating: boolean
  error: unknown
}

/** Clave de React Query de una traducción: tipo de contenido, idioma y textos exactos enviados. */
export function translationQueryKey(
  contentType: TranslationContentType,
  language: TranslationSelection,
  texts: string[],
  movieTitle?: string,
) {
  return ['translation', contentType, language, movieTitle ?? null, texts] as const
}

/**
 * Traduce en un único pedido por lote (`texts`) los textos no vacíos y devuelve el resultado
 * alineado con la entrada original (los vacíos o `null` se omiten del pedido y quedan en `null`).
 * Con `language === 'original'` no pide nada. Cachea por (tipo, idioma, textos) sin vencimiento:
 * volver a un idioma ya pedido no vuelve a llamar al Gateway. Una consulta en error no tiene
 * datos, así que al volver a elegir ese idioma se pide de nuevo.
 */
export function useTranslatedTexts(
  texts: (string | null | undefined)[],
  language: TranslationSelection,
  { contentType, movieTitle, onError }: UseTranslatedTextsOptions,
): TranslatedTextsResult {
  const indexes: number[] = []
  const payload: string[] = []
  texts.forEach((text, index) => {
    const trimmed = text?.trim()
    if (trimmed) {
      indexes.push(index)
      payload.push(trimmed)
    }
  })

  const enabled = language !== 'original' && payload.length > 0
  const queryKey = translationQueryKey(contentType, language, payload, movieTitle)

  const query = useQuery({
    queryKey,
    queryFn: async ({ signal }) => {
      if (language === 'original') return payload
      try {
        return await translateTexts(
          {
            texts: payload,
            targetLanguage: language,
            contentType,
            ...(movieTitle ? { movieTitle, preserveTitle: true } : {}),
          },
          signal,
        )
      } catch (error) {
        if (!signal.aborted && !isAbortError(error)) onError?.(error)
        throw error
      }
    },
    enabled,
    staleTime: Infinity,
    gcTime: 30 * 60 * 1000,
    retry: false,
  })

  let translated: (string | null)[] | null = null
  if (enabled && query.data) {
    const aligned: (string | null)[] = texts.map(() => null)
    indexes.forEach((originalIndex, position) => {
      aligned[originalIndex] = query.data[position] ?? null
    })
    translated = aligned
  }

  return {
    translated,
    isTranslating: enabled && query.isFetching && !query.data,
    error: enabled ? query.error : null,
  }
}
