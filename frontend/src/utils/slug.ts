import type { Movie } from '../types/catalog'

export function toMovieSlug(title: string): string {
  return title
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

export function getMoviePath(movie: Pick<Movie, 'id' | 'title'>): string {
  const slug = toMovieSlug(movie.title)
  return `/movies/${encodeURIComponent(slug || movie.id)}`
}
