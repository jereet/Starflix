import type { FastifyInstance } from 'fastify';
import type {
  MovieDetailResponse,
  MovieSummary,
  PaginatedResponse,
  Review,
} from '../schemas/contracts.js';
import {
  parseListMoviesQuery,
  parseMovieIdParam,
  parseMovieReviewsQuery,
} from '../schemas/movies.js';
import type { CatalogService } from '../services/catalogService.js';

export function registerMoviesRoutes(app: FastifyInstance, catalogService: CatalogService): void {
  app.get('/internal/movies', async (request): Promise<PaginatedResponse<MovieSummary>> => {
    const params = parseListMoviesQuery(request.query);
    return catalogService.listMovies(params);
  });

  app.get('/internal/movies/:id', async (request): Promise<MovieDetailResponse> => {
    const id = parseMovieIdParam(request.params);
    return catalogService.getMovieById(id);
  });

  app.get('/internal/movies/:id/reviews', async (request): Promise<PaginatedResponse<Review>> => {
    const movieId = parseMovieIdParam(request.params);
    const { page, limit } = parseMovieReviewsQuery(request.query);
    return catalogService.getMovieReviews({ movieId, page, limit });
  });
}
