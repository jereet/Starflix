import { ApiRequestError } from '../api/client'
import { isValidUserId } from '../types/user'
import type {
  CreateInteractionInput,
  InteractionAcceptedResponse,
} from '../types/interaction'
import { getMockMovieById, upsertMockReview } from './catalog'
import { MOCK_USERS } from './users'

let mockInteractionSequence = 1

export function submitMockInteraction(
  input: CreateInteractionInput,
): InteractionAcceptedResponse {
  if (!Number.isInteger(input.rating) || input.rating < 1 || input.rating > 5) {
    throw new ApiRequestError(
      400,
      'INVALID_RATING',
      'La calificación debe ser un número entero entre 1 y 5.',
    )
  }

  if (!isValidUserId(input.userId)) {
    throw new ApiRequestError(
      400,
      'INVALID_USER',
      'El identificador de usuario no pertenece al catálogo.',
    )
  }

  const movie = getMockMovieById(input.movieId)
  if (!movie) {
    throw new ApiRequestError(
      404,
      'MOVIE_NOT_FOUND',
      'La película seleccionada no existe en el catálogo.',
    )
  }

  const trimmedComment = (input.comment ?? '').trim()
  const queuedAt = new Date().toISOString()
  const interactionId = `int_${String(mockInteractionSequence).padStart(6, '0')}`
  mockInteractionSequence += 1

  const user = MOCK_USERS.find((candidate) => candidate.id === input.userId)

  // Simulate async worker persistence (idempotent upsert by (userId, movieId))
  upsertMockReview({
    movieId: movie.id,
    userId: input.userId,
    userName: user?.displayName ?? input.userId,
    rating: input.rating,
    comment: trimmedComment,
    date: queuedAt,
  })

  return {
    interactionId,
    status: 'queued',
    movieId: movie.id,
    userId: input.userId,
    rating: input.rating,
    comment: trimmedComment,
    queuedAt,
  }
}
