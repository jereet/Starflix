import { apiFetch } from './client'
import type {
  CreateInteractionInput,
  InteractionAcceptedResponse,
  UserInteractionResponse,
} from '../types/interaction'

/** Clave de React Query de la reseña vigente del usuario para una película. */
export function userInteractionQueryKey(movieId: string, userId: string | null) {
  return ['interaction', movieId, userId] as const
}

/**
 * Obtiene la reseña vigente del usuario para una película (`review: null` si todavía no votó).
 * Responde `423 SYSTEM_NOT_READY` mientras las interacciones no estén habilitadas.
 */
export async function fetchUserInteraction(
  movieId: string,
  userId: string,
  signal?: AbortSignal,
): Promise<UserInteractionResponse> {
  const searchParams = new URLSearchParams()
  searchParams.set('movieId', movieId)
  searchParams.set('userId', userId)

  const response = await apiFetch<Partial<UserInteractionResponse>>(
    `/interactions?${searchParams.toString()}`,
    { signal },
  )

  return { review: response.review ?? null }
}

export async function submitInteraction(
  input: CreateInteractionInput,
): Promise<InteractionAcceptedResponse> {
  const payload: CreateInteractionInput = {
    movieId: input.movieId,
    userId: input.userId,
    rating: input.rating,
    comment: (input.comment ?? '').trim(),
  }

  return apiFetch<InteractionAcceptedResponse>('/interactions', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      movie_id: payload.movieId,
      user_id: payload.userId,
      rating: payload.rating,
      comment: payload.comment,
    }),
  })
}
