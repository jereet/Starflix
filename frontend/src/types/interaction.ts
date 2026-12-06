export interface CreateInteractionInput {
  movieId: string
  userId: string
  rating: number
  comment?: string
}

export interface InteractionAcceptedResponse {
  interactionId: string
  status: 'queued'
  movieId: string
  userId: string
  rating: number
  comment: string
  queuedAt: string
}
