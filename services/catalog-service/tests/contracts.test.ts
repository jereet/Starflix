import { describe, expect, it, vi } from 'vitest';
import { z } from 'zod';
import { buildApp } from '../src/app.js';
import { MockRepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { serviceUnavailable } from '../src/errors/httpErrors.js';

const curationStatusSchema = z.enum(['pending', 'running', 'done', 'degraded']);

const movieImdbSchema = z.object({
  rating: z.number().nullable(),
  votes: z.number().int().nullable(),
  id: z.number().int().nullable().optional(),
});

const movieSummarySchema = z.object({
  id: z.string().regex(/^[a-f0-9]{24}$/i),
  title: z.string().min(1),
  year: z.number().int().nullable(),
  runtime: z.number().int().nullable(),
  genres: z.array(z.string()),
  directors: z.array(z.string()),
  cast: z.array(z.string()),
  plot: z.string().nullable(),
  fullplot: z.string().nullable(),
  poster: z.string().nullable(),
  imdb: movieImdbSchema.nullable(),
  released: z.string().nullable(),
  rated: z.string().nullable(),
});

const movieDetailResponseSchema = movieSummarySchema.extend({
  writers: z.array(z.string()),
  languages: z.array(z.string()),
  countries: z.array(z.string()),
  awards: z
    .object({
      wins: z.number().int().nullable(),
      nominations: z.number().int().nullable(),
      text: z.string().nullable(),
    })
    .nullable(),
  metacritic: z.number().int().nullable(),
  type: z.string().nullable(),
  partial: z.boolean(),
  curationStatus: curationStatusSchema,
});

const reviewSchema = z.object({
  id: z.string().min(1),
  movieId: z.string().regex(/^[a-f0-9]{24}$/i),
  userId: z.string().min(1),
  userName: z.string().nullable(),
  rating: z.number().int().nullable(),
  comment: z.string(),
  date: z.string().nullable(),
  source: z.string().nullable(),
});

function paginatedResponseSchema<T extends z.ZodTypeAny>(itemSchema: T) {
  return z.object({
    items: z.array(itemSchema),
    page: z.number().int().min(1),
    limit: z.number().int().min(1),
    total: z.number().int().min(0),
    totalPages: z.number().int().min(0),
    hasNextPage: z.boolean(),
    hasPrevPage: z.boolean(),
    partial: z.boolean(),
    curationStatus: curationStatusSchema,
  });
}

const usersResponseSchema = z.object({
  items: z.array(
    z.object({
      id: z.string().regex(/^usr_(000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$/),
      displayName: z.string().min(1),
    }),
  ),
  total: z.number().int().min(0),
});

const apiErrorBodySchema = z.object({
  error: z.object({
    code: z.string().min(1),
    message: z.string().min(1),
  }),
});

describe('HTTP contracts for api-gateway and frontend consumers', () => {
  it('validates the full catalog browsing journey (health -> movies -> detail -> reviews -> users)', async () => {
    const client = new MockRepositoryClient({ curationStatus: 'running' });
    const app = buildApp({
      config: loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'graphql' }),
      repositoryClient: client,
    });

    // 1. Health check
    const healthRes = await app.inject({ method: 'GET', url: '/health' });
    expect(healthRes.statusCode).toBe(200);
    expect(healthRes.headers['content-type']).toContain('application/json');
    expect(healthRes.json()).toEqual({ status: 'ok', repository: 'connected' });

    // 2. Explore catalog during curation (partial=true)
    const listRes = await app.inject({ method: 'GET', url: '/internal/movies?page=1&limit=12' });
    expect(listRes.statusCode).toBe(200);
    expect(listRes.headers['x-catalog-partial']).toBe('true');
    expect(listRes.headers['x-curation-status']).toBe('running');
    const listBody = paginatedResponseSchema(movieSummarySchema).parse(listRes.json());
    expect(listBody.partial).toBe(true);
    expect(listBody.items.length).toBeGreaterThan(0);

    // Transition simulated curation to done
    client.setCurationStatus('done');

    const movieId = listBody.items[0]!.id;

    // 3. Movie detail after curation (partial=false)
    const detailRes = await app.inject({ method: 'GET', url: `/internal/movies/${movieId}` });
    expect(detailRes.statusCode).toBe(200);
    expect(detailRes.headers['x-catalog-partial']).toBe('false');
    expect(detailRes.headers['x-curation-status']).toBe('done');
    const detailBody = movieDetailResponseSchema.parse(detailRes.json());
    expect(detailBody.id).toBe(movieId);
    expect(detailBody.partial).toBe(false);

    // 4. Movie reviews sorted descending by date
    const reviewsRes = await app.inject({
      method: 'GET',
      url: `/internal/movies/${movieId}/reviews?page=1&limit=5`,
    });
    expect(reviewsRes.statusCode).toBe(200);
    expect(reviewsRes.headers['x-catalog-partial']).toBe('false');
    const reviewsBody = paginatedResponseSchema(reviewSchema).parse(reviewsRes.json());
    expect(reviewsBody.items.length).toBeGreaterThan(1);
    const timestamps = reviewsBody.items.map((item) => Date.parse(item.date ?? ''));
    for (let i = 1; i < timestamps.length; i += 1) {
      expect(timestamps[i - 1]!).toBeGreaterThanOrEqual(timestamps[i]!);
    }

    // 5. User selector query
    const usersRes = await app.inject({ method: 'GET', url: '/internal/users?q=usr_000' });
    expect(usersRes.statusCode).toBe(200);
    const usersBody = usersResponseSchema.parse(usersRes.json());
    expect(usersBody.total).toBeGreaterThan(0);

    await app.close();
  });

  it('enforces the uniform error envelope across 400, 404, and 503 responses', async () => {
    const client = new MockRepositoryClient();
    const app = buildApp({
      config: loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'graphql' }),
      repositoryClient: client,
    });

    const badQuery = await app.inject({ method: 'GET', url: '/internal/movies?limit=999' });
    expect(badQuery.statusCode).toBe(400);
    expect(apiErrorBodySchema.parse(badQuery.json()).error.code).toBe('BAD_USER_INPUT');

    const badId = await app.inject({ method: 'GET', url: '/internal/movies/invalid' });
    expect(badId.statusCode).toBe(400);
    expect(apiErrorBodySchema.parse(badId.json()).error.code).toBe('BAD_USER_INPUT');

    const missingMovie = await app.inject({
      method: 'GET',
      url: '/internal/movies/64f999999999999999999999',
    });
    expect(missingMovie.statusCode).toBe(404);
    expect(apiErrorBodySchema.parse(missingMovie.json()).error.code).toBe('MOVIE_NOT_FOUND');

    const unknownRoute = await app.inject({ method: 'GET', url: '/internal/does-not-exist' });
    expect(unknownRoute.statusCode).toBe(404);
    expect(apiErrorBodySchema.parse(unknownRoute.json()).error.code).toBe('ROUTE_NOT_FOUND');

    vi.spyOn(client, 'listMovies').mockRejectedValueOnce(
      serviceUnavailable('El servicio repository no está disponible.'),
    );
    const unavailable = await app.inject({ method: 'GET', url: '/internal/movies' });
    expect(unavailable.statusCode).toBe(503);
    expect(apiErrorBodySchema.parse(unavailable.json()).error.code).toBe('REPOSITORY_UNAVAILABLE');

    await app.close();
  });
});
