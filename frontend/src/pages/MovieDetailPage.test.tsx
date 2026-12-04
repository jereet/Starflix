import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MovieDetailPage } from './MovieDetailPage'
import { UserProvider } from '../context/UserProvider'
import { resetMockReviews } from '../mocks/catalog'
import * as catalogApi from '../api/catalog'
import type { Movie } from '../types/catalog'

const LocationDisplay = () => {
  const location = useLocation()
  return (
    <output data-testid="location-full">
      {location.pathname}
      {location.search}
    </output>
  )
}

function renderMovieDetail(initialEntry: string) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <UserProvider>
        <MemoryRouter initialEntries={[initialEntry]}>
          <Routes>
            <Route
              path="/movies/:slug"
              element={
                <>
                  <MovieDetailPage />
                  <LocationDisplay />
                </>
              }
            />
            <Route
              path="/movies"
              element={
                <>
                  <h1>Catálogo de películas</h1>
                  <LocationDisplay />
                </>
              }
            />
          </Routes>
        </MemoryRouter>
      </UserProvider>
    </QueryClientProvider>,
  )
}

const fullMovieFixture: Movie = {
  id: '64f000000000000000000001',
  title: 'Blade Runner',
  year: 1982,
  runtime: 117,
  genres: ['Sci-Fi', 'Thriller'],
  directors: ['Ridley Scott'],
  cast: ['Harrison Ford', 'Rutger Hauer', 'Sean Young'],
  plot: 'Un blade runner debe perseguir a cuatro replicantes fugitivos.',
  fullplot:
    'En un Los Ángeles futurista, Rick Deckard es convocado de su retiro para localizar y retirar a cuatro replicantes Nexus-6 que regresaron a la Tierra.',
  poster: 'https://example.com/posters/blade-runner.jpg',
  imdb: { rating: 8.2, votes: 419589 },
  released: '1982-06-25T00:00:00Z',
  rated: 'R',
}

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
  resetMockReviews()
})

describe('MovieDetailPage', () => {
  it('renders complete movie details, credits, poster image and paginated reviews in descending order', async () => {
    const user = userEvent.setup()
    vi.spyOn(catalogApi, 'fetchMovieById').mockResolvedValueOnce(fullMovieFixture)

    renderMovieDetail('/movies/blade-runner')

    expect(await screen.findByRole('heading', { name: 'Blade Runner' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /más de/i })).not.toBeInTheDocument()

    // Poster image rendered with explicit attributes
    const posterImg = screen.getByRole('img', { name: /póster de blade runner/i })
    expect(posterImg).toHaveAttribute('src', 'https://example.com/posters/blade-runner.jpg')
    expect(posterImg).toHaveAttribute('width', '400')
    expect(posterImg).toHaveAttribute('height', '600')

    // Short and extended synopsis
    expect(screen.getByText(/cuatro replicantes fugitivos/i)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /sinopsis extendida/i })).toBeInTheDocument()
    expect(screen.getByText(/rick deckard es convocado/i)).toBeInTheDocument()

    // Director & cast
    expect(screen.getAllByText('Ridley Scott').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('Harrison Ford')).toBeInTheDocument()
    expect(screen.getByText('Rutger Hauer')).toBeInTheDocument()
    expect(screen.getByText('Sean Young')).toBeInTheDocument()

    // Technical sidebar
    const sidebar = screen.getByRole('complementary', { name: /ficha técnica/i })
    expect(within(sidebar).getByText('1982')).toBeInTheDocument()
    expect(within(sidebar).getByText('117 min')).toBeInTheDocument()
    expect(within(sidebar).getByText('8.2 / 10')).toBeInTheDocument()

    // Reviews section: 7 mock reviews -> page 1 of 2, sorted newest first
    expect(
      await screen.findByText(/7 reseñas · ordenadas por fecha más reciente/i),
    ).toBeInTheDocument()
    const reviewsRegion = screen.getByRole('region', { name: /reseñas de la comunidad/i })
    const reviewItems = within(reviewsRegion).getAllByRole('listitem')
    expect(reviewItems).toHaveLength(5)
    expect(within(reviewItems[0]).getByText('Alice Smith')).toBeInTheDocument()
    expect(within(reviewItems[4]).getByText('Sofía Herrera')).toBeInTheDocument()
    expect(within(reviewsRegion).queryByText(/rating inferido/i)).not.toBeInTheDocument()
    expect(within(reviewsRegion).getByText(/página 1 de 2 \(7 reseñas\)/i)).toBeInTheDocument()

    // Navigate to page 2 of reviews
    const reviewsNav = screen.getByRole('navigation', { name: /paginación de reseñas/i })
    await user.click(within(reviewsNav).getByRole('button', { name: /página siguiente/i }))

    await waitFor(() => {
      expect(screen.getByTestId('location-full')).toHaveTextContent(
        '/movies/blade-runner?reviewsPage=2',
      )
    })
    expect(await screen.findByText('Diego Ruiz')).toBeInTheDocument()
    expect(screen.getByText('Carla Gómez')).toBeInTheDocument()

    // Similar movies rail renders related titles, excludes the current movie, and appears above #reviews
    const similarRail = await screen.findByRole('region', {
      name: /lista horizontal de películas similares/i,
    })
    expect(within(similarRail).getAllByRole('link').length).toBeGreaterThan(0)
    expect(
      within(similarRail).queryByRole('link', { name: /blade runner/i }),
    ).not.toBeInTheDocument()

    const similarSection = document.getElementById('similar')
    const reviewsContainer = document.getElementById('reviews')
    expect(similarSection).not.toBeNull()
    expect(reviewsContainer).not.toBeNull()
    expect(
      similarSection!.compareDocumentPosition(reviewsContainer!) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('shows brand placeholder when poster is missing and handles image load failure gracefully', async () => {
    renderMovieDetail('/movies/the-quiet-town')

    expect(await screen.findByRole('heading', { name: 'The Quiet Town' })).toBeInTheDocument()
    expect(
      screen.getByRole('img', { name: /sin póster disponible para the quiet town/i }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /póster de the quiet town/i })).not.toBeInTheDocument()
  })

  it('falls back to brand placeholder if poster image errors', async () => {
    vi.spyOn(catalogApi, 'fetchMovieById').mockResolvedValueOnce(fullMovieFixture)

    renderMovieDetail('/movies/blade-runner')

    const posterImg = await screen.findByRole('img', { name: /póster de blade runner/i })
    fireEvent.error(posterImg)

    expect(
      screen.getByRole('img', { name: /sin póster disponible para blade runner/i }),
    ).toBeInTheDocument()
  })

  it('renders empty state for reviews when a movie has no reviews', async () => {
    renderMovieDetail('/movies/the-quiet-town')

    expect(await screen.findByRole('heading', { name: 'The Quiet Town' })).toBeInTheDocument()
    expect(
      await screen.findByRole('heading', { name: /todavía no hay reseñas/i }),
    ).toBeInTheDocument()
  })

  it('renders 404 state for non-existent movie and navigates back to catalog', async () => {
    const user = userEvent.setup()
    renderMovieDetail('/movies/pelicula-inexistente-999')

    expect(
      await screen.findByRole('heading', { name: /película no encontrada/i }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /volver al catálogo/i }))

    expect(await screen.findByRole('heading', { name: /catálogo de películas/i })).toBeInTheDocument()
    expect(screen.getByTestId('location-full')).toHaveTextContent('/movies')
  })

  it('scrolls directly to #reviews when navigated with #reviews hash', async () => {
    const scrollIntoViewMock = vi.fn()
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', {
      value: scrollIntoViewMock,
      configurable: true,
      writable: true,
    })

    renderMovieDetail('/movies/blade-runner#reviews')

    expect(await screen.findByRole('heading', { name: 'Blade Runner' })).toBeInTheDocument()

    await waitFor(() => {
      expect(scrollIntoViewMock).toHaveBeenCalled()
    })
  })

  it('renders error state and recovers on retry when fetch fails', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(catalogApi, 'fetchMovieById')
      .mockRejectedValueOnce(new Error('Error temporal de red'))

    renderMovieDetail('/movies/blade-runner')

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/error temporal de red/i)).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(await screen.findByRole('heading', { name: 'Blade Runner' })).toBeInTheDocument()
  })
})
