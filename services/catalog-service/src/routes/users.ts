import type { FastifyInstance } from 'fastify';
import type { UsersResponse } from '../schemas/contracts.js';
import { parseListUsersQuery } from '../schemas/users.js';
import type { CatalogService } from '../services/catalogService.js';

export function registerUsersRoutes(app: FastifyInstance, catalogService: CatalogService): void {
  app.get('/internal/users', async (request): Promise<UsersResponse> => {
    const params = parseListUsersQuery(request.query);
    return catalogService.listUsers(params);
  });
}
