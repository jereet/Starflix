import type { Movie } from '../types/catalog'

const OBJECT_ID_REGEX = /^[a-f0-9]{24}$/i

/** Indica si el valor tiene formato de ObjectId de MongoDB (24 caracteres hexadecimales). */
export function isMovieId(value: string): boolean {
  return OBJECT_ID_REGEX.test(value)
}

/** Ruta de la ficha de una película: `/movies/<id>`. */
export function getMoviePath(movie: Pick<Movie, 'id'>): string {
  return `/movies/${encodeURIComponent(movie.id)}`
}
