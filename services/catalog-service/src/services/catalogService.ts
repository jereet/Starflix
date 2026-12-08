import type {
  GetMovieReviewsParams,
  ListMoviesParams,
  ListUsersParams,
  PageResult,
  RepositoryClient,
} from '../clients/index.js';
import { notFound } from '../errors/httpErrors.js';
import type { MovieDetail, MovieSummary, Review, UsersResponse } from '../schemas/contracts.js';

export class CatalogService {
  constructor(private readonly repositoryClient: RepositoryClient) {}

  async listMovies(params: ListMoviesParams): Promise<PageResult<MovieSummary>> {
    return this.repositoryClient.listMovies(params);
  }

  async getMovieById(id: string): Promise<MovieDetail> {
    const movie = await this.repositoryClient.getMovieById(id);
    if (!movie) {
      throw notFound('La película solicitada no existe.', 'MOVIE_NOT_FOUND');
    }

    return movie;
  }

  async getMovieReviews(params: GetMovieReviewsParams): Promise<PageResult<Review>> {
    const { movieExists, reviews } = await this.repositoryClient.getMovieReviews(params);

    if (!movieExists) {
      throw notFound('La película solicitada no existe.', 'MOVIE_NOT_FOUND');
    }

    return reviews;
  }

  async listUsers(params: ListUsersParams): Promise<UsersResponse> {
    return this.repositoryClient.listUsers(params);
  }
}
