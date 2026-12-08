import { describe, expect, it, vi } from 'vitest';
import { buildApp } from '../src/app.js';
import { MockRepositoryClient, type RepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { serviceUnavailable } from '../src/errors/httpErrors.js';
import type { MovieDetailResponse, PaginatedResponse, Review } from '../src/schemas/contracts.js';

function createTestApp(repositoryClient?: RepositoryClient) {
  const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
  return buildApp({
    config,
    repositoryClient: repositoryClient ?? new MockRepositoryClient(),
  });
}

describe('GET /internal/movies/:id', () => {
  it('returns complete movie detail including fullplot, credits, awards, and partial metadata', async () => {
    const app = createTestApp();

    const response = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001',
    });

    expect(response.statusCode).toBe(200);
    expect(response.headers['x-catalog-partial']).toBe('false');
    expect(response.headers['x-curation-status']).toBe('done');

    const body = response.json<MovieDetailResponse>();
    expect(body.id).toBe('64f000000000000000000001');
    expect(body.title).toBe('Blade Runner');
    expect(body.plot).toContain('blade runner');
    expect(body.fullplot).toContain('cyberpunk');
    expect(body.directors).toEqual(['Ridley Scott']);
    expect(body.writers).toContain('Hampton Fancher');
    expect(body.awards?.wins).toBe(13);
    expect(body.metacritic).toBe(88);
    expect(body.partial).toBe(false);
    expect(body.curationStatus).toBe('done');

    await app.close();
  });

  it('returns sparse movies cleanly with null/empty optional fields and partial flag during curation', async () => {
    const client = new MockRepositoryClient({ curationStatus: 'running' });
    const app = createTestApp(client);

    const response = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000004',
    });

    expect(response.statusCode).toBe(200);
    expect(response.headers['x-catalog-partial']).toBe('true');
    expect(response.headers['x-curation-status']).toBe('running');

    const body = response.json<MovieDetailResponse>();
    expect(body.title).toBe('Sparse Movie');
    expect(body.fullplot).toBeNull();
    expect(body.runtime).toBeNull();
    expect(body.genres).toEqual([]);
    expect(body.directors).toEqual([]);
    expect(body.cast).toEqual([]);
    expect(body.partial).toBe(true);
    expect(body.curationStatus).toBe('running');

    await app.close();
  });

  it('returns 404 MOVIE_NOT_FOUND when movie does not exist and 400 for invalid ObjectId', async () => {
    const app = createTestApp();

    const notFoundRes = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f999999999999999999999',
    });
    expect(notFoundRes.statusCode).toBe(404);
    expect(notFoundRes.json()).toEqual({
      error: {
        code: 'MOVIE_NOT_FOUND',
        message: 'La película solicitada no existe.',
      },
    });

    const invalidRes = await app.inject({
      method: 'GET',
      url: '/internal/movies/not-an-object-id',
    });
    expect(invalidRes.statusCode).toBe(400);
    expect(invalidRes.json()).toEqual({
      error: {
        code: 'BAD_USER_INPUT',
        message: expect.stringContaining('id') as string,
      },
    });

    await app.close();
  });
});

describe('GET /internal/movies/:id/reviews', () => {
  it('returns reviews sorted by date descending with default limit=5 and supports pagination', async () => {
    const app = createTestApp();

    const defaultRes = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews',
    });
    const defaultBody = defaultRes.json<PaginatedResponse<Review>>();
    expect(defaultRes.statusCode).toBe(200);
    expect(defaultBody.page).toBe(1);
    expect(defaultBody.limit).toBe(5);
    expect(defaultBody.total).toBe(3);
    expect(defaultBody.totalPages).toBe(1);
    expect(defaultBody.hasNextPage).toBe(false);
    expect(defaultBody.hasPrevPage).toBe(false);
    expect(defaultBody.items.map((r) => r.id)).toEqual([
      '64f100000000000000000002',
      '64f100000000000000000003',
      '64f100000000000000000001',
    ]);

    const page1 = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews?page=1&limit=2',
    });
    const body1 = page1.json<PaginatedResponse<Review>>();
    expect(body1.items.map((r) => r.id)).toEqual([
      '64f100000000000000000002',
      '64f100000000000000000003',
    ]);
    expect(body1.hasNextPage).toBe(true);
    expect(body1.hasPrevPage).toBe(false);

    const page2 = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews?page=2&limit=2',
    });
    const body2 = page2.json<PaginatedResponse<Review>>();
    expect(body2.items.map((r) => r.id)).toEqual(['64f100000000000000000001']);
    expect(body2.hasNextPage).toBe(false);
    expect(body2.hasPrevPage).toBe(true);

    await app.close();
  });

  it('returns an empty list without error for an existing movie with no reviews', async () => {
    const client = new MockRepositoryClient({ curationStatus: 'pending' });
    const app = createTestApp(client);

    const response = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000004/reviews',
    });

    expect(response.statusCode).toBe(200);
    expect(response.headers['x-catalog-partial']).toBe('true');
    expect(response.headers['x-curation-status']).toBe('pending');

    const body = response.json<PaginatedResponse<Review>>();
    expect(body).toEqual({
      items: [],
      page: 1,
      limit: 5,
      total: 0,
      totalPages: 0,
      hasNextPage: false,
      hasPrevPage: false,
      partial: true,
      curationStatus: 'pending',
    });

    await app.close();
  });

  it('returns 404 when movie does not exist, 400 on invalid params, and 503 on repository error', async () => {
    const client = new MockRepositoryClient();
    const app = createTestApp(client);

    const missing = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f999999999999999999999/reviews',
    });
    expect(missing.statusCode).toBe(404);
    expect(missing.json()).toEqual({
      error: {
        code: 'MOVIE_NOT_FOUND',
        message: 'La película solicitada no existe.',
      },
    });

    const badId = await app.inject({ method: 'GET', url: '/internal/movies/bad/reviews' });
    expect(badId.statusCode).toBe(400);

    const badPage = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews?page=0',
    });
    expect(badPage.statusCode).toBe(400);

    const badLimit = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews?limit=101',
    });
    expect(badLimit.statusCode).toBe(400);

    vi.spyOn(client, 'getMovieReviews').mockRejectedValueOnce(
      serviceUnavailable('El servicio repository no está disponible.'),
    );
    const down = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f000000000000000000001/reviews',
    });
    expect(down.statusCode).toBe(503);
    expect(down.json()).toEqual({
      error: {
        code: 'REPOSITORY_UNAVAILABLE',
        message: 'El servicio repository no está disponible.',
      },
    });

    await app.close();
  });
});
