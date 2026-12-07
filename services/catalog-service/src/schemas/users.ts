import { z } from 'zod';
import type { ListUsersParams } from '../clients/index.js';

export const DEFAULT_USERS_LIMIT = 50;
export const MAX_USERS_LIMIT = 100;

const rawListUsersQuerySchema = z.object({
  q: z.string().optional(),
  limit: z.preprocess(
    (value) => (value === undefined ? DEFAULT_USERS_LIMIT : value),
    z.coerce.number().int().min(1).max(MAX_USERS_LIMIT),
  ),
});

export function parseListUsersQuery(query: unknown): ListUsersParams {
  const parsed = rawListUsersQuerySchema.parse(query);
  const trimmedQ = parsed.q?.trim();

  const params: ListUsersParams = {
    limit: parsed.limit,
  };

  if (trimmedQ) {
    params.q = trimmedQ;
  }

  return params;
}
