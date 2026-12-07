import type { ZodError } from 'zod';
import type { ApiErrorBody } from '../schemas/contracts.js';

export type ErrorCode =
  | 'BAD_USER_INPUT'
  | 'MOVIE_NOT_FOUND'
  | 'NOT_FOUND'
  | 'ROUTE_NOT_FOUND'
  | 'REPOSITORY_UNAVAILABLE'
  | 'INTERNAL_ERROR';

export class AppError extends Error {
  readonly statusCode: number;
  readonly code: ErrorCode;

  constructor(statusCode: number, code: ErrorCode, message: string) {
    super(message);
    this.name = 'AppError';
    this.statusCode = statusCode;
    this.code = code;
  }
}

export function badRequest(message: string, code: ErrorCode = 'BAD_USER_INPUT'): AppError {
  return new AppError(400, code, message);
}

export function notFound(message: string, code: ErrorCode = 'NOT_FOUND'): AppError {
  return new AppError(404, code, message);
}

export function serviceUnavailable(
  message: string,
  code: ErrorCode = 'REPOSITORY_UNAVAILABLE',
): AppError {
  return new AppError(503, code, message);
}

export function formatErrorBody(code: string, message: string): ApiErrorBody {
  return {
    error: {
      code,
      message,
    },
  };
}

export function formatZodError(error: ZodError): string {
  const details = error.issues
    .map((issue) => {
      const path = issue.path.join('.');
      return path ? `${path}: ${issue.message}` : issue.message;
    })
    .join('; ');
  return details || 'Parámetros de entrada inválidos.';
}
