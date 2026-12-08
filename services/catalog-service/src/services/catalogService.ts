import type {
  GetMovieReviewsParams,
  ListMoviesParams,
  ListMoviesResult,
  ListUsersParams,
  PageResult,
  RepositoryClient,
} from '../clients/index.js';
import { notFound } from '../errors/httpErrors.js';
import type { CurationStatus, MovieDetail, Review, UsersResponse } from '../schemas/contracts.js';

export interface MovieDetailWithCuration {
  movie: MovieDetail;
  curationStatus: CurationStatus;
}

export interface MovieReviewsWithCuration {
  reviews: PageResult<Review>;
  curationStatus: CurationStatus;
}

export class CatalogService {
  constructor(private readonly repositoryClient: RepositoryClient) {}

  async listMovies(params: ListMoviesParams): Promise<ListMoviesResult> {
    return this.repositoryClient.listMovies(params);
  }

  async getMovieById(id: string): Promise<MovieDetailWithCuration> {
    const { movie, curationStatus } = await this.repositoryClient.getMovieById(id);
    if (!movie) {
      throw notFound('La película solicitada no existe.', 'MOVIE_NOT_FOUND');
    }

    return { movie, curationStatus };
  }

  async getMovieReviews(params: GetMovieReviewsParams): Promise<MovieReviewsWithCuration> {
    const { movieExists, reviews, curationStatus } =
      await this.repositoryClient.getMovieReviews(params);

    if (!movieExists) {
      throw notFound('La película solicitada no existe.', 'MOVIE_NOT_FOUND');
    }

    return { reviews, curationStatus };
  }

  async listUsers(params: ListUsersParams): Promise<UsersResponse> {
    return this.repositoryClient.listUsers(params);
  }
}
