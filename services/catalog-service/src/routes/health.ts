import type { FastifyInstance } from 'fastify';
import type { AppConfig } from '../config/env.js';
import { serviceUnavailable } from '../errors/httpErrors.js';
import type { HealthResponse } from '../schemas/contracts.js';

export type HealthChecker = () => Promise<boolean>;

export interface HealthRouteDeps {
  config: AppConfig;
  checkRepositoryHealth: HealthChecker;
}

export function registerHealthRoute(
  app: FastifyInstance,
  { config, checkRepositoryHealth }: HealthRouteDeps,
): void {
  app.get('/health', async (): Promise<HealthResponse> => {
    if (config.REPOSITORY_MODE === 'mock') {
      return { status: 'ok', repository: 'mock' };
    }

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
