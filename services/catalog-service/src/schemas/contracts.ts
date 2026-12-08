export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
  };
}

export interface PaginatedResponse<T> {
  items: T[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
  hasNextPage: boolean;
  hasPrevPage: boolean;
}

export interface MovieImdb {
  rating: number | null;
  votes: number | null;
  id?: number | null;
}

export interface MovieAwards {
  wins: number | null;
  nominations: number | null;
  text: string | null;
}

export interface MovieSummary {
  id: string;
  title: string;
  year: number | null;
  runtime: number | null;
  genres: string[];
  directors: string[];
  cast: string[];
  plot: string | null;
  fullplot: string | null;
  poster: string | null;
  imdb: MovieImdb | null;
  released: string | null;
  rated: string | null;
}

export interface MovieDetail extends MovieSummary {
  writers: string[];
  languages: string[];
  countries: string[];
  awards: MovieAwards | null;
  metacritic: number | null;
  type: string | null;
}

export type MovieDetailResponse = MovieDetail;

export interface Review {
  id: string;
  movieId: string;
  userId: string;
  userName: string | null;
  rating: number | null;
  comment: string;
  date: string | null;
  source: string | null;
}

export interface UserReview extends Review {
  movieTitle: string;
}

export interface UserReviewsResponse {
  items: UserReview[];
}

export interface User {
  id: string;
  displayName: string;
}

export interface UsersResponse {
  items: User[];
  total: number;
}

export interface HealthResponse {
  status: 'ok';
  repository: 'connected';
}
