import { z } from 'zod';
import type { ListMoviesParams } from '../clients/index.js';

export const DEFAULT_MOVIES_PAGE = 1;
export const DEFAULT_MOVIES_LIMIT = 12;
export const DEFAULT_REVIEWS_PAGE = 1;
export const DEFAULT_REVIEWS_LIMIT = 5;
export const MAX_PAGE_LIMIT = 100;

const OBJECT_ID_REGEX = /^[a-f0-9]{24}$/i;

function integerQueryParam(defaultValue: number, max?: number) {
  const base = z.coerce.number().int().min(1);
  const schema = max !== undefined ? base.max(max) : base;

  return z.preprocess((value) => (value === undefined ? defaultValue : value), schema);
}

const rawListMoviesQuerySchema = z.object({
  page: integerQueryParam(DEFAULT_MOVIES_PAGE),
  limit: integerQueryParam(DEFAULT_MOVIES_LIMIT, MAX_PAGE_LIMIT),
  q: z.string().optional(),
  genre: z.union([z.string(), z.array(z.string())]).optional(),
});

const movieIdParamsSchema = z.object({
  id: z
    .string()
    .trim()
    .regex(OBJECT_ID_REGEX, 'El identificador debe ser un ObjectId hexadecimal de 24 caracteres.'),
});

const rawMovieReviewsQuerySchema = z.object({
  page: integerQueryParam(DEFAULT_REVIEWS_PAGE),
  limit: integerQueryParam(DEFAULT_REVIEWS_LIMIT, MAX_PAGE_LIMIT),
});

function parseGenresParam(value: string | string[] | undefined): string[] {
  if (value === undefined) {
    return [];
  }

  const rawValues = Array.isArray(value) ? value : [value];
  const normalized = rawValues
    .flatMap((entry) => entry.split(','))
    .map((entry) => entry.trim())
    .filter((entry) => entry.length > 0);

  return Array.from(new Set(normalized));
}

export function parseListMoviesQuery(query: unknown): ListMoviesParams {
  const parsed = rawListMoviesQuerySchema.parse(query);
  const trimmedQ = parsed.q?.trim();
  const parsedGenres = parseGenresParam(parsed.genre);

  const params: ListMoviesParams = {
    page: parsed.page,
    limit: parsed.limit,
  };

  if (trimmedQ) {
    params.q = trimmedQ;
  }

  if (parsedGenres.length === 1) {
    params.genre = parsedGenres[0];
  } else if (parsedGenres.length > 1) {
    params.genres = parsedGenres;
  }

  return params;
}

export function parseMovieIdParam(params: unknown): string {
  return movieIdParamsSchema.parse(params).id;
}

export interface MovieReviewsPagination {
  page: number;
  limit: number;
}

export function parseMovieReviewsQuery(query: unknown): MovieReviewsPagination {
  return rawMovieReviewsQuerySchema.parse(query);
}
