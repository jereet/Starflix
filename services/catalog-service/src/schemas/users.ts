import { z } from 'zod';
import type { GetUserReviewsParams, ListUsersParams } from '../clients/index.js';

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

export const DEFAULT_USER_REVIEWS_MIN_RATING = 1;
export const DEFAULT_USER_REVIEWS_LIMIT = 10;
export const MAX_USER_REVIEWS_LIMIT = 100;

const USER_ID_REGEX = /^usr_(000[1-9]|00[1-9]\d|0[1-9]\d{2}|1\d{3}|2000)$/;

const userIdParamsSchema = z.object({
  userId: z
    .string()
    .trim()
    .regex(USER_ID_REGEX, 'El identificador de usuario debe tener el formato usr_0001..usr_2000.'),
});

function defaultedInt(defaultValue: number, min: number, max: number) {
  return z.preprocess(
    (value) => (value === undefined ? defaultValue : value),
    z.coerce.number().int().min(min).max(max),
  );
}

const rawUserReviewsQuerySchema = z.object({
  minRating: defaultedInt(DEFAULT_USER_REVIEWS_MIN_RATING, 1, 5),
  limit: defaultedInt(DEFAULT_USER_REVIEWS_LIMIT, 1, MAX_USER_REVIEWS_LIMIT),
});

export function parseUserReviewsRequest(params: unknown, query: unknown): GetUserReviewsParams {
  const { userId } = userIdParamsSchema.parse(params);
  const { minRating, limit } = rawUserReviewsQuerySchema.parse(query);
  return { userId, minRating, limit };
}
