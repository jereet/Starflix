import { afterEach, describe, expect, it, vi } from 'vitest';
import { GraphqlRepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { AppError } from '../src/errors/httpErrors.js';
import { MockRepositoryClient } from './support/mockRepositoryClient.js';

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('GraphqlRepositoryClient', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  const config = loadConfig({
    LOG_LEVEL: 'silent',
    REPOSITORY_URL: 'http://repository:8000',
    REPOSITORY_TIMEOUT_MS: '1500',
  });

  it('sends listMovies GraphQL query with variables and returns the page without querying systemState', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValueOnce(
      jsonResponse({
        data: {
          movies: {
            items: [
              {
                id: '64f000000000000000000001',
                title: 'Blade Runner',
                year: 1982,
                runtime: 117,
                genres: ['Sci-Fi'],
                directors: ['Ridley Scott'],
                cast: ['Harrison Ford'],
                plot: 'Short plot',
                fullplot: 'Full plot',
                poster: null,
                imdb: { rating: 8.2, votes: 419589 },
                released: '1982-06-25T00:00:00Z',
                rated: 'R',
              },
            ],
            page: 1,
            limit: 12,
            total: 1,
            totalPages: 1,
            hasNextPage: false,
            hasPrevPage: false,
          },
        },
      }),
    );
    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);
    const result = await client.listMovies({
      page: 1,
      limit: 12,
      q: 'blade',
      genres: ['Sci-Fi', 'Thriller'],
    });

    expect(result).not.toHaveProperty('curationStatus');
    expect(result.items).toHaveLength(1);
    expect(result.items[0]?.title).toBe('Blade Runner');

    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(url).toBe('http://repository:8000/internal/graphql');
    expect(init?.method).toBe('POST');
    expect(typeof init?.body).toBe('string');
    const sentBody = JSON.parse(init?.body as string) as {
      query: string;
      variables: Record<string, unknown>;
    };
    expect(sentBody.query).not.toContain('systemState');
    expect(sentBody.variables).toEqual({
      page: 1,
      limit: 12,
      q: 'blade',
      genre: null,
      genres: ['Sci-Fi', 'Thriller'],
    });
  });

  it('fetches movie detail, movie reviews (with existence check), and users', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          data: {
            movie: {
              id: '64f000000000000000000001',
              title: 'Blade Runner',
              year: 1982,
              runtime: 117,
              genres: ['Sci-Fi'],
              directors: ['Ridley Scott'],
              cast: ['Harrison Ford'],
              writers: ['Hampton Fancher'],
              languages: ['English'],
              countries: ['USA'],
              plot: 'Short',
              fullplot: 'Full',
              poster: null,
              imdb: { rating: 8.2, votes: 419589, id: 83658 },
              awards: { wins: 13, nominations: 15, text: 'Wins' },
              metacritic: 88,
              rated: 'R',
              released: '1982-06-25T00:00:00Z',
              type: 'movie',
            },
          },
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          data: {
            movie: null,
            reviewsByMovie: {
              items: [],
              page: 1,
              limit: 5,
              total: 0,
              totalPages: 0,
              hasNextPage: false,
              hasPrevPage: false,
            },
          },
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          data: {
            users: {
              items: [{ id: 'usr_0001', displayName: 'Alice Smith' }],
              total: 1,
            },
          },
        }),
      );
    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);

    const detail = await client.getMovieById('64f000000000000000000001');
    expect(detail?.metacritic).toBe(88);

    const reviews = await client.getMovieReviews({
      movieId: '64f999999999999999999999',
      page: 1,
      limit: 5,
    });
    expect(reviews.movieExists).toBe(false);
    expect(reviews.reviews.items).toEqual([]);

    const users = await client.listUsers({ q: 'usr_0001', limit: 50 });
    expect(users).toEqual({
      items: [{ id: 'usr_0001', displayName: 'Alice Smith' }],
      total: 1,
    });
  });

  it('sends reviewsByUser query with userId, minRating and limit', async () => {
    const item = {
      id: '64f200000000000000000001',
      movieId: '64f000000000000000000001',
      movieTitle: 'Blade Runner',
      userId: 'usr_0001',
      userName: 'Alice Smith',
      rating: 5,
      comment: '',
      date: '2025-01-01T00:00:00Z',
      source: 'dataset',
    };
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(jsonResponse({ data: { reviewsByUser: [item] } }));
    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);
    const result = await client.getUserReviews({ userId: 'usr_0001', minRating: 4, limit: 3 });

    expect(result).toEqual([item]);
    const [, init] = fetchMock.mock.calls[0] ?? [];
    const sentBody = JSON.parse(init?.body as string) as {
      query: string;
      variables: Record<string, unknown>;
    };
    expect(sentBody.query).toContain('reviewsByUser');
    expect(sentBody.query).toContain('movieTitle');
    expect(sentBody.variables).toEqual({ userId: 'usr_0001', minRating: 4, limit: 3 });
  });

  it('maps GraphQL extension error codes to uniform AppError statuses', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockResolvedValueOnce(
        jsonResponse({
          data: null,
          errors: [{ message: 'ObjectId inválido.', extensions: { code: 'BAD_USER_INPUT' } }],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          data: null,
          errors: [{ message: 'No encontrado.', extensions: { code: 'NOT_FOUND' } }],
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          data: null,
          errors: [{ message: 'Mongo caído.', extensions: { code: 'DATABASE_UNAVAILABLE' } }],
        }),
      );
    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);

    await expect(client.getMovieById('bad')).rejects.toMatchObject({
      statusCode: 400,
      code: 'BAD_USER_INPUT',
      message: 'ObjectId inválido.',
    });

    await expect(client.getMovieById('64f000000000000000000099')).rejects.toMatchObject({
      statusCode: 404,
      code: 'NOT_FOUND',
      message: 'No encontrado.',
    });

    await expect(client.listMovies({ page: 1, limit: 12 })).rejects.toMatchObject({
      statusCode: 503,
      code: 'REPOSITORY_UNAVAILABLE',
    });
  });

  it('throws 503 REPOSITORY_UNAVAILABLE on network failure, non-2xx HTTP, invalid JSON, or missing data', async () => {
    const fetchMock = vi
      .fn<typeof fetch>()
      .mockRejectedValueOnce(new Error('timeout'))
      .mockResolvedValueOnce(new Response('Bad Gateway', { status: 502 }))
      .mockResolvedValueOnce(new Response('not-json', { status: 200 }))
      .mockResolvedValueOnce(jsonResponse({ data: null }));
    vi.stubGlobal('fetch', fetchMock);

    const client = new GraphqlRepositoryClient(config);

    for (let i = 0; i < 4; i += 1) {
      await expect(client.listUsers({ limit: 10 })).rejects.toSatisfy((error: unknown) => {
        return (
          error instanceof AppError &&
          error.statusCode === 503 &&
          error.code === 'REPOSITORY_UNAVAILABLE'
        );
      });
    }
  });
});

describe('MockRepositoryClient (doble de prueba)', () => {
  it('supports pagination, title search, single and multi genre filtering, ', async () => {
    const client = new MockRepositoryClient();

    const page1 = await client.listMovies({ page: 1, limit: 2 });
    expect(page1.items).toHaveLength(2);
    expect(page1.total).toBe(5);
    expect(page1.totalPages).toBe(3);
    expect(page1.hasNextPage).toBe(true);
    expect(page1.hasPrevPage).toBe(false);

    const outOfRange = await client.listMovies({ page: 10, limit: 2 });
    expect(outOfRange.items).toEqual([]);
    expect(outOfRange.hasNextPage).toBe(false);
    expect(outOfRange.hasPrevPage).toBe(true);

    const searched = await client.listMovies({ page: 1, limit: 10, q: 'BLADE' });
    expect(searched.items.map((m) => m.title)).toEqual(['Blade Runner']);

    const byGenre = await client.listMovies({ page: 1, limit: 10, genre: 'Drama' });
    expect(byGenre.items.map((m) => m.title)).toEqual([
      'Interstellar',
      'Parasite',
      'The Quiet Town',
    ]);

    const byMultiGenreAndQuery = await client.listMovies({
      page: 1,
      limit: 10,
      q: 'quiet',
      genres: ['Mystery', 'Sci-Fi'],
    });
    expect(byMultiGenreAndQuery.items.map((m) => m.title)).toEqual(['The Quiet Town']);
  });

  it('handles movie detail lookup, sparse movie, missing id, and invalid ObjectId', async () => {
    const client = new MockRepositoryClient();

    const found = await client.getMovieById('64f000000000000000000001');
    expect(found?.title).toBe('Blade Runner');
    expect(found?.writers).toContain('Hampton Fancher');

    const sparse = await client.getMovieById('64f000000000000000000004');
    expect(sparse?.fullplot).toBeNull();
    expect(sparse?.genres).toEqual([]);

    const missing = await client.getMovieById('64f999999999999999999999');
    expect(missing).toBeNull();

    await expect(client.getMovieById('invalid-id')).rejects.toMatchObject({
      statusCode: 400,
      code: 'BAD_USER_INPUT',
    });
  });

  it('sorts movie reviews descending by date and distinguishes missing movie vs empty reviews', async () => {
    const client = new MockRepositoryClient();

    const page1 = await client.getMovieReviews({
      movieId: '64f000000000000000000001',
      page: 1,
      limit: 2,
    });
    expect(page1.movieExists).toBe(true);
    expect(page1.reviews.total).toBe(3);
    expect(page1.reviews.hasNextPage).toBe(true);
    expect(page1.reviews.items.map((r) => r.id)).toEqual([
      '64f100000000000000000002',
      '64f100000000000000000003',
    ]);

    const empty = await client.getMovieReviews({
      movieId: '64f000000000000000000004',
      page: 1,
      limit: 5,
    });
    expect(empty.movieExists).toBe(true);
    expect(empty.reviews.items).toEqual([]);

    const missingMovie = await client.getMovieReviews({
      movieId: '64f999999999999999999999',
      page: 1,
      limit: 5,
    });
    expect(missingMovie.movieExists).toBe(false);
    expect(missingMovie.reviews.items).toEqual([]);
  });

  it('lists and filters users by id or displayName and tracks mock health state', async () => {
    const client = new MockRepositoryClient();

    const limited = await client.listUsers({ limit: 3 });
    expect(limited.total).toBe(10);
    expect(limited.items).toHaveLength(3);
    expect(limited.items[0]?.id).toBe('usr_0001');

    const byId = await client.listUsers({ q: 'usr_0010', limit: 50 });
    expect(byId).toEqual({
      items: [{ id: 'usr_0010', displayName: 'Julia Mendez' }],
      total: 1,
    });

    const byName = await client.listUsers({ q: 'alice', limit: 50 });
    expect(byName.items[0]?.id).toBe('usr_0001');

    expect(await client.checkHealth()).toBe(true);
    client.setHealthy(false);
    expect(await client.checkHealth()).toBe(false);
  });
});
