import type { Movie } from './catalog'

export type RecommendationStrategy = 'personalized' | 'popular' | 'content'

export interface RecommendationsResponse {
  items: Movie[]
  strategy: RecommendationStrategy
  userId: string | null
}

export interface SimilarMoviesResponse {
  items: Movie[]
  movieId: string
}
