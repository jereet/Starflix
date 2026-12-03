export interface MovieImdb {
  rating: number | null
  votes: number | null
}

export interface Movie {
  id: string
  title: string
  year: number | null
  runtime: number | null
  genres: string[]
  directors: string[]
  cast: string[]
  plot: string | null
  fullplot: string | null
  poster: string | null
  imdb: MovieImdb | null
  released: string | null
  rated?: string | null
}

export interface PaginatedResponse<T> {
  items: T[]
  page: number
  limit: number
  total: number
  totalPages: number
  hasNextPage: boolean
  hasPrevPage: boolean
}

export interface MoviesQueryParams {
  page?: number
  limit?: number
  q?: string
  genre?: string
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
  }
}

export interface GenreOption {
  value: string
  label: string
}

export interface ReviewLlmInference {
  applied: boolean
  model?: string | null
  confidence?: number | null
  justification?: string | null
}

export interface Review {
  id: string
  movieId: string
  userId: string
  userName?: string | null
  rating: number | null
  comment: string
  date: string
  source?: 'dataset' | 'user'
  llmInference?: ReviewLlmInference | null
}

export interface MovieReviewsQueryParams {
  page?: number
  limit?: number
}
