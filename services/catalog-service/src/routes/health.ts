import type { FastifyInstance } from 'fastify';
import { serviceUnavailable } from '../errors/httpErrors.js';
import type { HealthResponse } from '../schemas/contracts.js';

export type HealthChecker = () => Promise<boolean>;

export interface HealthRouteDeps {
  checkRepositoryHealth: HealthChecker;
}

export function registerHealthRoute(
  app: FastifyInstance,
  { checkRepositoryHealth }: HealthRouteDeps,
): void {
  app.get('/health', async (): Promise<HealthResponse> => {
    let isHealthy = false;
    try {
      isHealthy = await checkRepositoryHealth();
    } catch {
      isHealthy = false;
    }

    if (!isHealthy) {
      throw serviceUnavailable(
        'El servicio repository no está disponible.',
        'REPOSITORY_UNAVAILABLE',
      );
    }

    return { status: 'ok', repository: 'connected' };
  });
}
