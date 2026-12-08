import type { AppConfig } from '../config/env.js';
import { GraphqlRepositoryClient } from './graphqlRepositoryClient.js';
import { MockRepositoryClient } from './mockRepositoryClient.js';
import type { RepositoryClient } from './repositoryClient.js';

export function createRepositoryClient(config: AppConfig): RepositoryClient {
  if (config.REPOSITORY_MODE === 'mock') {
    return new MockRepositoryClient();
  }
  return new GraphqlRepositoryClient(config);
}

export { GraphqlRepositoryClient } from './graphqlRepositoryClient.js';
export { MockRepositoryClient, type MockRepositoryClientOptions } from './mockRepositoryClient.js';
export type {
  GetMovieResult,
  GetMovieReviewsParams,
  GetMovieReviewsResult,
  ListMoviesParams,
  ListMoviesResult,
  ListUsersParams,
  PageResult,
  RepositoryClient,
} from './repositoryClient.js';
