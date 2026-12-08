import { describe, expect, it } from 'vitest';
import { buildApp } from '../src/app.js';
import { loadConfig } from '../src/config/env.js';

describe('loadConfig', () => {
  it('loads default values when environment variables are omitted', () => {
    const config = loadConfig({});

    expect(config).toEqual({
      PORT: 3001,
      HOST: '0.0.0.0',
      LOG_LEVEL: 'info',
      REPOSITORY_MODE: 'graphql',
      REPOSITORY_URL: 'http://repository:8000',
      REPOSITORY_TIMEOUT_MS: 5000,
    });
  });

  it('parses custom environment variables and trims trailing slashes on REPOSITORY_URL', () => {
    const config = loadConfig({
      PORT: '4000',
      HOST: '127.0.0.1',
      LOG_LEVEL: 'debug',
      REPOSITORY_MODE: 'mock',
      REPOSITORY_URL: 'http://localhost:8000///',
      REPOSITORY_TIMEOUT_MS: '2500',
    });

    expect(config).toEqual({
      PORT: 4000,
      HOST: '127.0.0.1',
      LOG_LEVEL: 'debug',
      REPOSITORY_MODE: 'mock',
      REPOSITORY_URL: 'http://localhost:8000',
      REPOSITORY_TIMEOUT_MS: 2500,
    });
  });

  it('rejects invalid port values', () => {
    expect(() => loadConfig({ PORT: '0' })).toThrow(/Invalid environment configuration/);
    expect(() => loadConfig({ PORT: 'not-a-port' })).toThrow(/Invalid environment configuration/);
  });

  it('rejects unsupported repository modes', () => {
    expect(() => loadConfig({ REPOSITORY_MODE: 'mongo' })).toThrow(
      /Invalid environment configuration/,
    );
  });

  it('rejects invalid REPOSITORY_URL and REPOSITORY_TIMEOUT_MS', () => {
    expect(() => loadConfig({ REPOSITORY_URL: 'not-a-url' })).toThrow(
      /Invalid environment configuration/,
    );
    expect(() => loadConfig({ REPOSITORY_TIMEOUT_MS: '50' })).toThrow(
      /Invalid environment configuration/,
    );
  });
});

describe('buildApp', () => {
  it('creates and closes a Fastify instance cleanly', async () => {
    const config = loadConfig({ LOG_LEVEL: 'silent', REPOSITORY_MODE: 'mock' });
    const app = buildApp({ config });

    await app.ready();
    await app.close();
  });
});
