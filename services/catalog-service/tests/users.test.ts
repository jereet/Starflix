import { describe, expect, it, vi } from 'vitest';
import { buildApp } from '../src/app.js';
import type { RepositoryClient } from '../src/clients/index.js';
import { loadConfig } from '../src/config/env.js';
import { serviceUnavailable } from '../src/errors/httpErrors.js';
import type { UsersResponse } from '../src/schemas/contracts.js';
import { MockRepositoryClient } from './support/mockRepositoryClient.js';

function createTestApp(repositoryClient?: RepositoryClient) {
  const config = loadConfig({ LOG_LEVEL: 'silent' });
  return buildApp({
    config,
    repositoryClient: repositoryClient ?? new MockRepositoryClient(),
  });
}

describe('GET /internal/users', () => {
  it('returns users with default limit=50 aligned to UsersResponse contract', async () => {
    const client = new MockRepositoryClient();
    const listUsersSpy = vi.spyOn(client, 'listUsers');
    const app = createTestApp(client);

    const response = await app.inject({ method: 'GET', url: '/internal/users' });

    expect(response.statusCode).toBe(200);
    const body = response.json<UsersResponse>();
    expect(body.total).toBe(10);
    expect(body.items).toHaveLength(10);
    expect(body.items[0]).toEqual({ id: 'usr_0001', displayName: 'Alice Smith' });
    expect(listUsersSpy).toHaveBeenCalledWith({ limit: 50 });

    await app.close();
  });

  it('filters users by id prefix or displayName and handles empty matches', async () => {
    const app = createTestApp();

    const byId = await app.inject({ method: 'GET', url: '/internal/users?q=usr_0001' });
    expect(byId.statusCode).toBe(200);
    expect(byId.json<UsersResponse>()).toEqual({
      items: [{ id: 'usr_0001', displayName: 'Alice Smith' }],
      total: 1,
    });

    const byName = await app.inject({ method: 'GET', url: '/internal/users?q=  BRUNO  ' });
    expect(byName.statusCode).toBe(200);
    expect(byName.json<UsersResponse>()).toEqual({
      items: [{ id: 'usr_0002', displayName: 'Bruno Diaz' }],
      total: 1,
    });

    const empty = await app.inject({ method: 'GET', url: '/internal/users?q=usr_9999' });
    expect(empty.statusCode).toBe(200);
    expect(empty.json<UsersResponse>()).toEqual({
      items: [],
      total: 0,
    });

    await app.close();
  });

  it('respects limit while reporting full total count', async () => {
    const app = createTestApp();

    const response = await app.inject({ method: 'GET', url: '/internal/users?limit=3' });
    expect(response.statusCode).toBe(200);

    const body = response.json<UsersResponse>();
    expect(body.total).toBe(10);
    expect(body.items).toHaveLength(3);
    expect(body.items.map((u) => u.id)).toEqual(['usr_0001', 'usr_0002', 'usr_0003']);

    await app.close();
  });

  it('rejects invalid limit with 400 and propagates 503 when repository fails', async () => {
    const client = new MockRepositoryClient();
    const app = createTestApp(client);

    for (const url of [
      '/internal/users?limit=0',
      '/internal/users?limit=101',
      '/internal/users?limit=abc',
    ]) {
      const response = await app.inject({ method: 'GET', url });
      expect(response.statusCode).toBe(400);
      expect(response.json()).toEqual({
        error: {
          code: 'BAD_USER_INPUT',
          message: expect.any(String) as string,
        },
      });
    }

    vi.spyOn(client, 'listUsers').mockRejectedValueOnce(
      serviceUnavailable('El servicio repository no está disponible.'),
    );
    const down = await app.inject({ method: 'GET', url: '/internal/users' });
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
