import { apiFetch, USE_MOCKS } from './client'
import { submitMockInteraction } from '../mocks/interactions'
import type {
  CreateInteractionInput,
  InteractionAcceptedResponse,
} from '../types/interaction'

export async function submitInteraction(
  input: CreateInteractionInput,
): Promise<InteractionAcceptedResponse> {
  const payload: CreateInteractionInput = {
    movieId: input.movieId,
    userId: input.userId,
    rating: input.rating,
    comment: (input.comment ?? '').trim(),
  }

  if (USE_MOCKS) {
    return submitMockInteraction(payload)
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
