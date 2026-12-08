import { describe, expect, it, vi } from 'vitest';
import { buildApp } from '../src/app.js';
import { MockRepositoryClient, type RepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { serviceUnavailable } from '../src/errors/httpErrors.js';
import type { MovieSummary, PaginatedResponse } from '../src/schemas/contracts.js';

function createTestApp(repositoryClient?: RepositoryClient) {
  const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
  return buildApp({
    config,
    repositoryClient: repositoryClient ?? new MockRepositoryClient(),
  });
}

describe('GET /internal/movies', () => {
  it('returns the first page with default page=1 and limit=12', async () => {
    const app = createTestApp();

    const response = await app.inject({ method: 'GET', url: '/internal/movies' });

    expect(response.statusCode).toBe(200);
    expect(response.headers['x-catalog-partial']).toBe('false');
    expect(response.headers['x-curation-status']).toBe('done');

    const body = response.json<PaginatedResponse<MovieSummary>>();
    expect(body.page).toBe(1);
    expect(body.limit).toBe(12);
    expect(body.total).toBe(5);
    expect(body.totalPages).toBe(1);
    expect(body.hasNextPage).toBe(false);
    expect(body.hasPrevPage).toBe(false);
    expect(body.partial).toBe(false);
    expect(body.curationStatus).toBe('done');
    expect(body.items.map((movie) => movie.title)).toEqual([
      'Blade Runner',
      'Interstellar',
      'Parasite',
      'Sparse Movie',
      'The Quiet Town',
    ]);

    await app.close();
  });

  it('paginates results and returns an empty list without error when page is out of range', async () => {
    const app = createTestApp();

    const page1 = await app.inject({ method: 'GET', url: '/internal/movies?page=1&limit=2' });
    const body1 = page1.json<PaginatedResponse<MovieSummary>>();
    expect(page1.statusCode).toBe(200);
    expect(body1.items.map((m) => m.title)).toEqual(['Blade Runner', 'Interstellar']);
    expect(body1.totalPages).toBe(3);
    expect(body1.hasNextPage).toBe(true);
    expect(body1.hasPrevPage).toBe(false);

    const page2 = await app.inject({ method: 'GET', url: '/internal/movies?page=2&limit=2' });
    const body2 = page2.json<PaginatedResponse<MovieSummary>>();
    expect(body2.items.map((m) => m.title)).toEqual(['Parasite', 'Sparse Movie']);
    expect(body2.hasNextPage).toBe(true);
    expect(body2.hasPrevPage).toBe(true);

    const outOfRange = await app.inject({
      method: 'GET',
      url: '/internal/movies?page=99&limit=2',
    });
    const bodyOut = outOfRange.json<PaginatedResponse<MovieSummary>>();
    expect(outOfRange.statusCode).toBe(200);
    expect(bodyOut.items).toEqual([]);
    expect(bodyOut.total).toBe(5);
    expect(bodyOut.hasNextPage).toBe(false);
    expect(bodyOut.hasPrevPage).toBe(true);

    await app.close();
  });

  it('searches by partial case-insensitive title and handles empty matches', async () => {
    const app = createTestApp();

    const found = await app.inject({ method: 'GET', url: '/internal/movies?q=BLADE' });
    const foundBody = found.json<PaginatedResponse<MovieSummary>>();
    expect(found.statusCode).toBe(200);
    expect(foundBody.items.map((m) => m.title)).toEqual(['Blade Runner']);
    expect(foundBody.total).toBe(1);

    const empty = await app.inject({ method: 'GET', url: '/internal/movies?q=no-existe-123' });
    const emptyBody = empty.json<PaginatedResponse<MovieSummary>>();
    expect(empty.statusCode).toBe(200);
    expect(emptyBody.items).toEqual([]);
    expect(emptyBody.total).toBe(0);
    expect(emptyBody.totalPages).toBe(0);
    expect(emptyBody.hasNextPage).toBe(false);
    expect(emptyBody.hasPrevPage).toBe(false);

    await app.close();
  });

  it('filters by single genre, comma-separated genres, repeated genre params, and combines with q', async () => {
    const client = new MockRepositoryClient();
    const listMoviesSpy = vi.spyOn(client, 'listMovies');
    const app = createTestApp(client);

    const single = await app.inject({ method: 'GET', url: '/internal/movies?genre=Drama' });
    expect(single.statusCode).toBe(200);
    expect(single.json<PaginatedResponse<MovieSummary>>().items.map((m) => m.title)).toEqual([
      'Interstellar',
      'Parasite',
      'The Quiet Town',
    ]);
    expect(listMoviesSpy).toHaveBeenLastCalledWith({
      page: 1,
      limit: 12,
      genre: 'Drama',
    });

    const commaSeparated = await app.inject({
      method: 'GET',
      url: '/internal/movies?genre=Mystery,Sci-Fi,Mystery',
    });
    expect(commaSeparated.statusCode).toBe(200);
    expect(
      commaSeparated.json<PaginatedResponse<MovieSummary>>().items.map((m) => m.title),
    ).toEqual(['Blade Runner', 'Interstellar', 'The Quiet Town']);
    expect(listMoviesSpy).toHaveBeenLastCalledWith({
      page: 1,
      limit: 12,
      genres: ['Mystery', 'Sci-Fi'],
    });

    const repeatedAndQuery = await app.inject({
      method: 'GET',
      url: '/internal/movies?genre=Mystery&genre=Sci-Fi&q=quiet&page=1&limit=5',
    });
    expect(repeatedAndQuery.statusCode).toBe(200);
    expect(
      repeatedAndQuery.json<PaginatedResponse<MovieSummary>>().items.map((m) => m.title),
    ).toEqual(['The Quiet Town']);
    expect(listMoviesSpy).toHaveBeenLastCalledWith({
      page: 1,
      limit: 5,
      q: 'quiet',
      genres: ['Mystery', 'Sci-Fi'],
    });

    await app.close();
  });

  it('explicitly flags partial responses while curation is running', async () => {
    const client = new MockRepositoryClient({ curationStatus: 'running' });
    const app = createTestApp(client);

    const response = await app.inject({ method: 'GET', url: '/internal/movies' });
    const body = response.json<PaginatedResponse<MovieSummary>>();

    expect(response.statusCode).toBe(200);
    expect(response.headers['x-catalog-partial']).toBe('true');
    expect(response.headers['x-curation-status']).toBe('running');
    expect(body.partial).toBe(true);
    expect(body.curationStatus).toBe('running');

    await app.close();
  });

  it('rejects invalid page and limit query parameters with 400 BAD_USER_INPUT', async () => {
    const app = createTestApp();
    const invalidUrls = [
      '/internal/movies?page=0',
      '/internal/movies?page=-2',
      '/internal/movies?page=abc',
      '/internal/movies?page=1.5',
      '/internal/movies?limit=0',
      '/internal/movies?limit=101',
      '/internal/movies?limit=abc',
    ];

    for (const url of invalidUrls) {
      const response = await app.inject({ method: 'GET', url });
      expect(response.statusCode).toBe(400);
      expect(response.json()).toEqual({
        error: {
          code: 'BAD_USER_INPUT',
          message: expect.any(String) as string,
        },
      });
    }

    await app.close();
  });

  it('propagates 503 REPOSITORY_UNAVAILABLE when repository client fails', async () => {
    const client = new MockRepositoryClient();
    vi.spyOn(client, 'listMovies').mockRejectedValueOnce(
      serviceUnavailable('El servicio repository no está disponible.', 'REPOSITORY_UNAVAILABLE'),
    );
    const app = createTestApp(client);

    const response = await app.inject({ method: 'GET', url: '/internal/movies' });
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
