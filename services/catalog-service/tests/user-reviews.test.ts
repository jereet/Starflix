import { describe, expect, it, vi } from 'vitest';
import { buildApp } from '../src/app.js';
import type { RepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { serviceUnavailable } from '../src/errors/httpErrors.js';
import type { Review, UserReviewsResponse } from '../src/schemas/contracts.js';
import { MockRepositoryClient } from './support/mockRepositoryClient.js';

const BLADE_RUNNER = '64f000000000000000000001';
const INTERSTELLAR = '64f000000000000000000002';
const PARASITE = '64f000000000000000000003';

function review(id: string, movieId: string, rating: number | null, date: string): Review {
  return {
    id,
    movieId,
    userId: 'usr_0007',
    userName: 'Gabriela Nunez',
    rating,
    comment: '',
    date,
    source: null,
  };
}

const USER_REVIEWS: Review[] = [
  review('64f200000000000000000001', BLADE_RUNNER, 4, '2025-05-01T00:00:00Z'),
  review('64f200000000000000000002', INTERSTELLAR, 5, '2024-01-01T00:00:00Z'),
  review('64f200000000000000000003', PARASITE, 3, '2025-06-01T00:00:00Z'),
  review('64f200000000000000000004', 'ffffffffffffffffffffffff', 5, '2025-07-01T00:00:00Z'),
];

function createTestApp(repositoryClient?: RepositoryClient) {
  const config = loadConfig({ LOG_LEVEL: 'silent' });
  return buildApp({
    config,
    repositoryClient: repositoryClient ?? new MockRepositoryClient({ reviews: USER_REVIEWS }),
  });
}

describe('GET /internal/users/:userId/reviews', () => {
  it('devuelve las reseñas positivas ordenadas por rating y fecha, con título', async () => {
    const client = new MockRepositoryClient({ reviews: USER_REVIEWS });
    const spy = vi.spyOn(client, 'getUserReviews');
    const app = createTestApp(client);

    const response = await app.inject({
      method: 'GET',
      url: '/internal/users/usr_0007/reviews?minRating=4&limit=3',
    });

    expect(response.statusCode).toBe(200);
    const body = response.json<UserReviewsResponse>();
    expect(body.items.map((item) => [item.movieTitle, item.rating])).toEqual([
      ['Interstellar', 5],
      ['Blade Runner', 4],
    ]);
    expect(spy).toHaveBeenCalledWith({ userId: 'usr_0007', minRating: 4, limit: 3 });

    await app.close();
  });

  it('usa minRating=1 y limit=10 por defecto y devuelve lista vacía sin reseñas', async () => {
    const client = new MockRepositoryClient({ reviews: USER_REVIEWS });
    const spy = vi.spyOn(client, 'getUserReviews');
    const app = createTestApp(client);

    const response = await app.inject({ method: 'GET', url: '/internal/users/usr_0001/reviews' });

    expect(response.statusCode).toBe(200);
    expect(response.json<UserReviewsResponse>()).toEqual({ items: [] });
    expect(spy).toHaveBeenCalledWith({ userId: 'usr_0001', minRating: 1, limit: 10 });

    await app.close();
  });

  it('rechaza userId, minRating o limit inválidos con 400', async () => {
    const app = createTestApp();

    for (const url of [
      '/internal/users/usr_0000/reviews',
      '/internal/users/usr_2001/reviews',
      '/internal/users/juan/reviews',
      '/internal/users/usr_0001/reviews?minRating=0',
      '/internal/users/usr_0001/reviews?minRating=6',
      '/internal/users/usr_0001/reviews?limit=0',
      '/internal/users/usr_0001/reviews?limit=101',
      '/internal/users/usr_0001/reviews?limit=abc',
    ]) {
      const response = await app.inject({ method: 'GET', url });
      expect(response.statusCode, url).toBe(400);
      expect(response.json()).toEqual({
        error: { code: 'BAD_USER_INPUT', message: expect.any(String) as string },
      });
    }

    await app.close();
  });

  it('propaga 503 cuando repository no está disponible', async () => {
    const client = new MockRepositoryClient();
    vi.spyOn(client, 'getUserReviews').mockRejectedValueOnce(
      serviceUnavailable('El servicio repository no está disponible.'),
    );
    const app = createTestApp(client);

    const response = await app.inject({ method: 'GET', url: '/internal/users/usr_0001/reviews' });
    expect(response.statusCode).toBe(503);
    expect(response.json<{ error: { code: string } }>().error.code).toBe('REPOSITORY_UNAVAILABLE');

    await app.close();
  });
});
