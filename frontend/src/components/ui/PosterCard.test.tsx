import { describe, expect, it } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { PosterCard } from './PosterCard'
import type { Movie } from '../../types/catalog'

const baseMovie: Movie = {
  id: 'movie-1',
  title: 'Blade Runner',
  year: 1982,
  runtime: 117,
  genres: ['Sci-Fi', 'Thriller'],
  directors: ['Ridley Scott'],
  cast: ['Harrison Ford'],
  plot: 'A blade runner hunts replicants.',
  fullplot: null,
  poster: 'https://example.com/blade-runner.jpg',
  imdb: { rating: 8.2, votes: 419589 },
  released: '1982-06-25T00:00:00Z',
}

describe('PosterCard', () => {
  it('renders poster image with lazy loading, metadata and link to detail', () => {
    render(
      <MemoryRouter>
        <PosterCard movie={baseMovie} />
      </MemoryRouter>,
    )

    const link = screen.getByRole('link')
    expect(link).toHaveAttribute('href', '/movies/blade-runner')

    const img = screen.getByRole('img', { name: /póster de blade runner/i })
    expect(img).toHaveAttribute('src', 'https://example.com/blade-runner.jpg')
    expect(img).toHaveAttribute('loading', 'lazy')
    expect(img).toHaveAttribute('decoding', 'async')
    expect(img).toHaveAttribute('width', '400')
    expect(img).toHaveAttribute('height', '600')

    expect(screen.getByText('1982 • Ciencia Ficción')).toBeInTheDocument()
    expect(screen.getByText('8.2')).toBeInTheDocument()
  })

  it('shows brand placeholder when poster is missing', () => {
    render(
      <MemoryRouter>
        <PosterCard movie={{ ...baseMovie, poster: null }} />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('img', { name: /sin póster disponible para blade runner/i }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /póster de blade runner/i })).not.toBeInTheDocument()
  })

  it('falls back to brand placeholder when image fails to load', () => {
    render(
      <MemoryRouter>
        <PosterCard movie={baseMovie} />
      </MemoryRouter>,
    )

    const img = screen.getByRole('img', { name: /póster de blade runner/i })
    fireEvent.error(img)

    expect(
      screen.getByRole('img', { name: /sin póster disponible para blade runner/i }),
    ).toBeInTheDocument()
  })
})
