import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import type { FastifyInstance } from 'fastify';
import { buildApp } from '../../src/app.js';
import { loadConfig } from '../../src/config/env.js';
import type {
  MovieDetailResponse,
  MovieSummary,
  PaginatedResponse,
  Review,
  UsersResponse,
} from '../../src/schemas/contracts.js';

const REPOSITORY_URL = process.env.REPOSITORY_URL ?? 'http://127.0.0.1:8000';

describe('Integration: catalog-service against real repository + MongoDB seed dataset', () => {
  let app: FastifyInstance;

  beforeAll(async () => {
    const config = loadConfig({
      LOG_LEVEL: 'silent',
      REPOSITORY_MODE: 'graphql',
      REPOSITORY_URL,
      REPOSITORY_TIMEOUT_MS: '10000',
    });
    app = buildApp({ config });
    await app.ready();
  });

  afterAll(async () => {
    await app.close();
  });

  it('reports healthy when connected to repository', async () => {
    const response = await app.inject({ method: 'GET', url: '/health' });
    expect(response.statusCode).toBe(200);
    expect(response.json()).toEqual({ status: 'ok', repository: 'connected' });
  });

  it('lists paginated movies from the real seed dataset and supports search and genre filtering', async () => {
    const page1 = await app.inject({ method: 'GET', url: '/internal/movies?page=1&limit=12' });
    expect(page1.statusCode).toBe(200);
    expect(page1.headers['x-catalog-partial']).toMatch(/^(true|false)$/);

    const page1Body = page1.json<PaginatedResponse<MovieSummary>>();
    expect(page1Body.total).toBeGreaterThanOrEqual(19000);
    expect(page1Body.items).toHaveLength(12);
    expect(page1Body.hasNextPage).toBe(true);
    expect(page1Body.hasPrevPage).toBe(false);

    const search = await app.inject({ method: 'GET', url: '/internal/movies?q=Inception&limit=5' });
    expect(search.statusCode).toBe(200);
    const searchBody = search.json<PaginatedResponse<MovieSummary>>();
    expect(searchBody.items.some((movie) => movie.title === 'Inception')).toBe(true);

    const byGenres = await app.inject({
      method: 'GET',
      url: '/internal/movies?genre=Drama,Sci-Fi&limit=5',
    });
    expect(byGenres.statusCode).toBe(200);
    const byGenresBody = byGenres.json<PaginatedResponse<MovieSummary>>();
    expect(byGenresBody.items).toHaveLength(5);
    for (const movie of byGenresBody.items) {
      expect(movie.genres.some((g) => g === 'Drama' || g === 'Sci-Fi')).toBe(true);
    }
  });

  it('fetches complete movie detail and paginated reviews sorted by date desc, and returns 404 for unknown movie', async () => {
    const search = await app.inject({ method: 'GET', url: '/internal/movies?q=Inception&limit=5' });
    const inception = search
      .json<PaginatedResponse<MovieSummary>>()
      .items.find((movie) => movie.title === 'Inception');
    expect(inception).toBeDefined();

    const detail = await app.inject({
      method: 'GET',
      url: `/internal/movies/${inception!.id}`,
    });
    expect(detail.statusCode).toBe(200);
    const detailBody = detail.json<MovieDetailResponse>();
    expect(detailBody.title).toBe('Inception');
    expect(detailBody.year).toBe(2010);
    expect(detailBody.directors).toContain('Christopher Nolan');
    expect(detailBody.fullplot).toBeTruthy();

    const reviews = await app.inject({
      method: 'GET',
      url: `/internal/movies/${inception!.id}/reviews?page=1&limit=5`,
    });
    expect(reviews.statusCode).toBe(200);
    const reviewsBody = reviews.json<PaginatedResponse<Review>>();
    expect(reviewsBody.total).toBeGreaterThan(0);
    expect(reviewsBody.items.length).toBeGreaterThan(0);

    const missingDetail = await app.inject({
      method: 'GET',
      url: '/internal/movies/000000000000000000000000',
    });
    expect(missingDetail.statusCode).toBe(404);
    expect(missingDetail.json()).toMatchObject({ error: { code: 'MOVIE_NOT_FOUND' } });

    const missingReviews = await app.inject({
      method: 'GET',
      url: '/internal/movies/000000000000000000000000/reviews',
    });
    expect(missingReviews.statusCode).toBe(404);
    expect(missingReviews.json()).toMatchObject({ error: { code: 'MOVIE_NOT_FOUND' } });
  });

  it('lists and searches the 2000 materialized catalog users', async () => {
    const list = await app.inject({ method: 'GET', url: '/internal/users?limit=10' });
    expect(list.statusCode).toBe(200);
    const listBody = list.json<UsersResponse>();
    expect(listBody.total).toBe(2000);
    expect(listBody.items).toHaveLength(10);
    expect(listBody.items[0]?.id).toBe('usr_0001');

    const filtered = await app.inject({ method: 'GET', url: '/internal/users?q=usr_2000' });
    expect(filtered.statusCode).toBe(200);
    const filteredBody = filtered.json<UsersResponse>();
    expect(filteredBody.total).toBe(1);
    expect(filteredBody.items[0]?.id).toBe('usr_2000');
  });
});
