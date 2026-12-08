import type {
  CurationStatus,
  MovieDetail,
  MovieSummary,
  Review,
  UsersResponse,
} from '../schemas/contracts.js';

export interface PageResult<T> {
  items: T[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
  hasNextPage: boolean;
  hasPrevPage: boolean;
}

export interface ListMoviesParams {
  page: number;
  limit: number;
  q?: string | undefined;
  genre?: string | undefined;
  genres?: string[] | undefined;
}

export interface ListMoviesResult {
  movies: PageResult<MovieSummary>;
  curationStatus: CurationStatus;
}

export interface GetMovieResult {
  movie: MovieDetail | null;
  curationStatus: CurationStatus;
}

export interface GetMovieReviewsParams {
  movieId: string;
  page: number;
  limit: number;
}

export interface GetMovieReviewsResult {
  movieExists: boolean;
  reviews: PageResult<Review>;
  curationStatus: CurationStatus;
}

export interface ListUsersParams {
  q?: string | undefined;
  limit: number;
}

export interface RepositoryClient {
  checkHealth(): Promise<boolean>;
  listMovies(params: ListMoviesParams): Promise<ListMoviesResult>;
  getMovieById(id: string): Promise<GetMovieResult>;
  getMovieReviews(params: GetMovieReviewsParams): Promise<GetMovieReviewsResult>;
  listUsers(params: ListUsersParams): Promise<UsersResponse>;
}
