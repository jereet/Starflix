import type { FastifyInstance } from 'fastify';
import type { UserReviewsResponse, UsersResponse } from '../schemas/contracts.js';
import { parseListUsersQuery, parseUserReviewsRequest } from '../schemas/users.js';
import type { CatalogService } from '../services/catalogService.js';

export function registerUsersRoutes(app: FastifyInstance, catalogService: CatalogService): void {
  app.get('/internal/users', async (request): Promise<UsersResponse> => {
    const params = parseListUsersQuery(request.query);
    return catalogService.listUsers(params);
  });

  app.get('/internal/users/:userId/reviews', async (request): Promise<UserReviewsResponse> => {
    const params = parseUserReviewsRequest(request.params, request.query);
    return catalogService.getUserReviews(params);
  });
}
