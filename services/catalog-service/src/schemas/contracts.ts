import type { FastifyReply } from 'fastify';

export type CurationStatus = 'pending' | 'running' | 'done' | 'degraded';

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
  };
}

export interface PartialResponseMetadata {
  partial: boolean;
  curationStatus: CurationStatus;
}

export interface PaginatedResponse<T> extends PartialResponseMetadata {
  items: T[];
  page: number;
  limit: number;
  total: number;
  totalPages: number;
  hasNextPage: boolean;
  hasPrevPage: boolean;
}

export interface MovieImdb {
  rating: number | null;
  votes: number | null;
  id?: number | null;
}

export interface MovieAwards {
  wins: number | null;
  nominations: number | null;
  text: string | null;
}

export interface MovieSummary {
  id: string;
  title: string;
  year: number | null;
  runtime: number | null;
  genres: string[];
  directors: string[];
  cast: string[];
  plot: string | null;
  fullplot: string | null;
  poster: string | null;
  imdb: MovieImdb | null;
  released: string | null;
  rated: string | null;
}

export interface MovieDetail extends MovieSummary {
  writers: string[];
  languages: string[];
  countries: string[];
  awards: MovieAwards | null;
  metacritic: number | null;
  type: string | null;
}

export type MovieDetailResponse = MovieDetail & PartialResponseMetadata;

export interface Review {
  id: string;
  movieId: string;
  userId: string;
  userName: string | null;
  rating: number | null;
  comment: string;
  date: string | null;
  source: string | null;
}

export interface User {
  id: string;
  displayName: string;
}

export interface UsersResponse {
  items: User[];
  total: number;
}

export interface HealthResponse {
  status: 'ok';
  repository: 'connected' | 'mock';
}

export function isPartialCurationStatus(status: CurationStatus): boolean {
  return status !== 'done';
}

export function applyPartialMetadata(
  reply: FastifyReply,
  curationStatus: CurationStatus,
): PartialResponseMetadata {
  const partial = isPartialCurationStatus(curationStatus);
  reply.header('X-Catalog-Partial', String(partial));
  reply.header('X-Curation-Status', curationStatus);
  return { partial, curationStatus };
}
