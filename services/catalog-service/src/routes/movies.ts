import type { FastifyInstance } from 'fastify';
import {
  applyPartialMetadata,
  type MovieDetailResponse,
  type MovieSummary,
  type PaginatedResponse,
  type Review,
} from '../schemas/contracts.js';
import {
  parseListMoviesQuery,
  parseMovieIdParam,
  parseMovieReviewsQuery,
} from '../schemas/movies.js';
import type { CatalogService } from '../services/catalogService.js';

export function registerMoviesRoutes(app: FastifyInstance, catalogService: CatalogService): void {
  app.get('/internal/movies', async (request, reply): Promise<PaginatedResponse<MovieSummary>> => {
    const params = parseListMoviesQuery(request.query);
    const { movies, curationStatus } = await catalogService.listMovies(params);
    const partialMeta = applyPartialMetadata(reply, curationStatus);

    return {
      ...movies,
      ...partialMeta,
    };
  });

  app.get('/internal/movies/:id', async (request, reply): Promise<MovieDetailResponse> => {
    const id = parseMovieIdParam(request.params);
    const { movie, curationStatus } = await catalogService.getMovieById(id);
    const partialMeta = applyPartialMetadata(reply, curationStatus);

    return {
      ...movie,
      ...partialMeta,
    };
  });

  app.get(
    '/internal/movies/:id/reviews',
    async (request, reply): Promise<PaginatedResponse<Review>> => {
      const movieId = parseMovieIdParam(request.params);
      const { page, limit } = parseMovieReviewsQuery(request.query);
      const { reviews, curationStatus } = await catalogService.getMovieReviews({
        movieId,
        page,
        limit,
      });
      const partialMeta = applyPartialMetadata(reply, curationStatus);

      return {
        ...reviews,
        ...partialMeta,
      };
    },
  );
}
