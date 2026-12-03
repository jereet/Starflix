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
