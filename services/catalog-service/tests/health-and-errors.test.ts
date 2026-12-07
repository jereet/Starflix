import { afterEach, describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { buildApp } from '../src/app.js';
import { GraphqlRepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { badRequest, notFound, serviceUnavailable } from '../src/errors/httpErrors.js';
import {
  applyPartialMetadata,
  isPartialCurationStatus,
  type CurationStatus,
} from '../src/schemas/contracts.js';

describe('GET /health', () => {
  it('returns 200 with repository=mock when REPOSITORY_MODE is mock', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
    const app = buildApp({ config });

    const response = await app.inject({ method: 'GET', url: '/health' });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ status: 'ok', repository: 'mock' });
    await app.close();
  });

  it('returns 200 with repository=connected when repository health check succeeds', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'graphql' });
    const app = buildApp({
      config,
      checkRepositoryHealth: () => Promise.resolve(true),
    });

    const response = await app.inject({ method: 'GET', url: '/health' });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ status: 'ok', repository: 'connected' });
    await app.close();
  });

  it('returns 503 with uniform error envelope when repository health check returns false', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'graphql' });
    const app = buildApp({
      config,
      checkRepositoryHealth: () => Promise.resolve(false),
    });

    const response = await app.inject({ method: 'GET', url: '/health' });

    expect(response.statusCode).toBe(503);
    expect(response.json()).toEqual({
      error: {
        code: 'REPOSITORY_UNAVAILABLE',
        message: 'El servicio repository no está disponible.',
      },
    });
    await app.close();
  });

  it('returns 503 when repository health check throws unexpectedly', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'graphql' });
    const app = buildApp({
      config,
      checkRepositoryHealth: () => Promise.reject(new Error('ECONNREFUSED')),
    });

    const response = await app.inject({ method: 'GET', url: '/health' });

    expect(response.statusCode).toBe(503);
    expect(response.json()).toEqual({
      error: {
        code: 'REPOSITORY_UNAVAILABLE',
        message: 'El servicio repository no está disponible.',
      },
    });
    await app.close();
  });
});

describe('GraphqlRepositoryClient.checkHealth', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('returns true on HTTP 200 and false on 503 or network failure', async () => {
    const config = loadConfig({
      LOG_LEVEL: 'silent',
      REPOSITORY_URL: 'http://repository:8000',
      REPOSITORY_TIMEOUT_MS: '1000',
    });

    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(JSON.stringify({ status: 'ok' }), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ error: {} }), { status: 503 }))
      .mockRejectedValueOnce(new Error('network error'));

    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);

    expect(await client.checkHealth()).toBe(true);
    expect(await client.checkHealth()).toBe(false);
    expect(await client.checkHealth()).toBe(false);
    expect(fetchMock).toHaveBeenCalledWith(
      'http://repository:8000/health',
      expect.objectContaining({ method: 'GET' }),
    );
  });
});

describe('Uniform error handling', () => {
  it('returns 404 uniform error for unknown routes', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
    const app = buildApp({ config });

    const response = await app.inject({ method: 'GET', url: '/internal/unknown' });

    expect(response.statusCode).toBe(404);
    expect(response.json()).toEqual({
      error: {
        code: 'ROUTE_NOT_FOUND',
        message: 'Ruta no encontrada: GET /internal/unknown',
      },
    });
    await app.close();
  });

  it('formats AppError, ZodError, and unexpected errors uniformly without leaking internals', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
    const app = buildApp({ config });

    app.get('/test/bad-request', () => {
      throw badRequest('Parámetro inválido.');
    });
    app.get('/test/not-found', () => {
      throw notFound('Película no encontrada.', 'MOVIE_NOT_FOUND');
    });
    app.get('/test/unavailable', () => {
      throw serviceUnavailable('Repository caído.');
    });
    app.get('/test/zod', () => {
      const schema = z.object({ page: z.coerce.number().int().min(1) });
      schema.parse({ page: '0' });
      return { ok: true };
    });
    app.get('/test/unhandled', () => {
      throw new Error('sensitive internal stack detail');
    });

    const r400 = await app.inject({ method: 'GET', url: '/test/bad-request' });
    expect(r400.statusCode).toBe(400);
    expect(r400.json()).toEqual({
      error: { code: 'BAD_USER_INPUT', message: 'Parámetro inválido.' },
    });

    const r404 = await app.inject({ method: 'GET', url: '/test/not-found' });
    expect(r404.statusCode).toBe(404);
    expect(r404.json()).toEqual({
      error: { code: 'MOVIE_NOT_FOUND', message: 'Película no encontrada.' },
    });

    const r503 = await app.inject({ method: 'GET', url: '/test/unavailable' });
    expect(r503.statusCode).toBe(503);
    expect(r503.json()).toEqual({
      error: { code: 'REPOSITORY_UNAVAILABLE', message: 'Repository caído.' },
    });

    const rZod = await app.inject({ method: 'GET', url: '/test/zod' });
    expect(rZod.statusCode).toBe(400);
    expect(rZod.json()).toEqual({
      error: {
        code: 'BAD_USER_INPUT',
        message: expect.stringContaining('page') as string,
      },
    });

    const r500 = await app.inject({ method: 'GET', url: '/test/unhandled' });
    expect(r500.statusCode).toBe(500);
    expect(r500.json()).toEqual({
      error: { code: 'INTERNAL_ERROR', message: 'Error interno del servidor.' },
    });
    expect(r500.body).not.toContain('sensitive internal stack detail');

    await app.close();
  });
});

describe('Partial response metadata', () => {
  it('flags non-done curation statuses as partial and sets response headers', async () => {
    expect(isPartialCurationStatus('pending')).toBe(true);
    expect(isPartialCurationStatus('running')).toBe(true);
    expect(isPartialCurationStatus('degraded')).toBe(true);
    expect(isPartialCurationStatus('done')).toBe(false);

    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
    const app = buildApp({ config });

    app.get<{ Querystring: { status: CurationStatus } }>('/test/partial', (request, reply) => {
      const meta = applyPartialMetadata(reply, request.query.status);
      return { ok: true, ...meta };
    });

    const runningRes = await app.inject({ method: 'GET', url: '/test/partial?status=running' });
    expect(runningRes.statusCode).toBe(200);
    expect(runningRes.headers['x-catalog-partial']).toBe('true');
    expect(runningRes.headers['x-curation-status']).toBe('running');
    expect(runningRes.json()).toEqual({ ok: true, partial: true, curationStatus: 'running' });

    const doneRes = await app.inject({ method: 'GET', url: '/test/partial?status=done' });
    expect(doneRes.statusCode).toBe(200);
    expect(doneRes.headers['x-catalog-partial']).toBe('false');
    expect(doneRes.headers['x-curation-status']).toBe('done');
    expect(doneRes.json()).toEqual({ ok: true, partial: false, curationStatus: 'done' });

    await app.close();
  });
});
