import type { GenreOption } from '../types/catalog'

export const GENRE_OPTIONS: GenreOption[] = [
  { value: 'Action', label: 'Acción' },
  { value: 'Adventure', label: 'Aventura' },
  { value: 'Animation', label: 'Animación' },
  { value: 'Comedy', label: 'Comedia' },
  { value: 'Crime', label: 'Crimen' },
  { value: 'Documentary', label: 'Documental' },
  { value: 'Drama', label: 'Drama' },
  { value: 'Horror', label: 'Terror' },
  { value: 'Mystery', label: 'Misterio' },
  { value: 'Romance', label: 'Romance' },
  { value: 'Sci-Fi', label: 'Ciencia Ficción' },
  { value: 'Thriller', label: 'Suspenso' },
]

export const GENRE_LABELS: Record<string, string> = Object.fromEntries(
  GENRE_OPTIONS.map((option) => [option.value, option.label]),
)

export function getGenreLabel(genre: string): string {
  return GENRE_LABELS[genre] ?? genre
}
