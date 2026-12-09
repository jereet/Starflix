import type {
  MovieDetail,
  MovieSummary,
  Review,
  UserReview,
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

export interface GetMovieReviewsParams {
  movieId: string;
  page: number;
  limit: number;
}

export interface GetMovieReviewsResult {
  movieExists: boolean;
  reviews: PageResult<Review>;
}

export interface ListUsersParams {
  q?: string | undefined;
  limit: number;
}

export interface GetUserReviewsParams {
  userId: string;
  minRating: number;
  limit: number;
}

export interface RepositoryClient {
  checkHealth(): Promise<boolean>;
  listMovies(params: ListMoviesParams): Promise<PageResult<MovieSummary>>;
  getMovieById(id: string): Promise<MovieDetail | null>;
  getMovieReviews(params: GetMovieReviewsParams): Promise<GetMovieReviewsResult>;
  listUsers(params: ListUsersParams): Promise<UsersResponse>;
  getUserReviews(params: GetUserReviewsParams): Promise<UserReview[]>;
}
