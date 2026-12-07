import Fastify, { type FastifyError, type FastifyInstance } from 'fastify';
import { ZodError } from 'zod';
import { createRepositoryClient, type RepositoryClient } from './clients/index.js';
import type { AppConfig } from './config/env.js';
import { AppError, formatErrorBody, formatZodError } from './errors/httpErrors.js';
import { registerHealthRoute, type HealthChecker } from './routes/health.js';
import { registerMoviesRoutes } from './routes/movies.js';
import { registerUsersRoutes } from './routes/users.js';
import { CatalogService } from './services/catalogService.js';

export interface BuildAppOptions {
  config: AppConfig;
  repositoryClient?: RepositoryClient;
  checkRepositoryHealth?: HealthChecker;
}

function isFastifyValidationError(error: unknown): error is FastifyError {
  return (
    typeof error === 'object' &&
    error !== null &&
    'validation' in error &&
    Array.isArray((error as FastifyError).validation)
  );
}

export function buildApp({
  config,
  repositoryClient,
  checkRepositoryHealth,
}: BuildAppOptions): FastifyInstance {
  const app = Fastify({
    logger: config.LOG_LEVEL === 'silent' ? false : { level: config.LOG_LEVEL },
  });

  const client = repositoryClient ?? createRepositoryClient(config);
  const catalogService = new CatalogService(client);

  app.setNotFoundHandler((request, reply) => {
    return reply
      .status(404)
      .send(
        formatErrorBody('ROUTE_NOT_FOUND', `Ruta no encontrada: ${request.method} ${request.url}`),
      );
  });

  app.setErrorHandler((error, request, reply) => {
    if (error instanceof AppError) {
      return reply.status(error.statusCode).send(formatErrorBody(error.code, error.message));
    }

    if (error instanceof ZodError) {
      return reply.status(400).send(formatErrorBody('BAD_USER_INPUT', formatZodError(error)));
    }

    if (isFastifyValidationError(error)) {
      return reply
        .status(400)
        .send(
          formatErrorBody('BAD_USER_INPUT', error.message || 'Parámetros de entrada inválidos.'),
        );
    }

    request.log.error({ err: error }, 'Unhandled error in catalog-service');
    return reply.status(500).send(formatErrorBody('INTERNAL_ERROR', 'Error interno del servidor.'));
  });

  registerHealthRoute(app, {
    config,
    checkRepositoryHealth: checkRepositoryHealth ?? (() => client.checkHealth()),
  });
  registerMoviesRoutes(app, catalogService);
  registerUsersRoutes(app, catalogService);

  return app;
}
