import { afterEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { MovieDetailPage } from './MovieDetailPage'
import { TopNotices } from '../components/layout/TopNotices'
import { ACTIVE_USER_STORAGE_KEY } from '../context/userContext'
import { FEATURE_NOTICE_TEXTS } from '../context/notificationsContext'
import * as catalogApi from '../api/catalog'
import { getFakeApi } from '../test/fakeApi'
import { TestProviders } from '../test/TestProviders'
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
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={[initialEntry]}>
        <TopNotices />
        <Routes>
          <Route
            path="/movies/:id"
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
    </TestProviders>,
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
})

describe('MovieDetailPage', () => {
  it('renders complete movie details, credits, poster image and paginated reviews in descending order', async () => {
    const user = userEvent.setup()
    vi.spyOn(catalogApi, 'fetchMovieById').mockResolvedValueOnce(fullMovieFixture)

    renderMovieDetail('/movies/64f000000000000000000001')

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

    // Reviews section: 7 fixture reviews -> page 1 of 2, sorted newest first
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
        '/movies/64f000000000000000000001?reviewsPage=2',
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
    renderMovieDetail('/movies/64f000000000000000000002')

    expect(await screen.findByRole('heading', { name: 'The Quiet Town' })).toBeInTheDocument()
    expect(
      screen.getByRole('img', { name: /sin póster disponible para the quiet town/i }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: /póster de the quiet town/i })).not.toBeInTheDocument()
  })

  it('falls back to brand placeholder if poster image errors', async () => {
    vi.spyOn(catalogApi, 'fetchMovieById').mockResolvedValueOnce(fullMovieFixture)

    renderMovieDetail('/movies/64f000000000000000000001')

    const posterImg = await screen.findByRole('img', { name: /póster de blade runner/i })
    fireEvent.error(posterImg)

    expect(
      screen.getByRole('img', { name: /sin póster disponible para blade runner/i }),
    ).toBeInTheDocument()
  })

  it('renders empty state for reviews when a movie has no reviews', async () => {
    renderMovieDetail('/movies/64f000000000000000000002')

    expect(await screen.findByRole('heading', { name: 'The Quiet Town' })).toBeInTheDocument()
    expect(
      await screen.findByRole('heading', { name: /todavía no hay reseñas/i }),
    ).toBeInTheDocument()
  })

  it('renders 404 state for a well-formed id that does not exist and navigates back to catalog', async () => {
    const user = userEvent.setup()
    renderMovieDetail('/movies/64f0000000000000000009ff')

    expect(
      await screen.findByRole('heading', { name: /película no encontrada/i }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /volver al catálogo/i }))

    expect(await screen.findByRole('heading', { name: /catálogo de películas/i })).toBeInTheDocument()
    expect(screen.getByTestId('location-full')).toHaveTextContent('/movies')
  })

  it('shows "Película no encontrada" without calling the API when the id is not an ObjectId', async () => {
    renderMovieDetail('/movies/blade-runner')

    expect(
      await screen.findByRole('heading', { name: /película no encontrada/i }),
    ).toBeInTheDocument()
    expect(getFakeApi().requestsTo('/api/movies/blade-runner')).toHaveLength(0)
  })

  it('scrolls directly to #reviews when navigated with #reviews hash', async () => {
    const scrollIntoViewMock = vi.fn()
    Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', {
      value: scrollIntoViewMock,
      configurable: true,
      writable: true,
    })

    renderMovieDetail('/movies/64f000000000000000000001#reviews')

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

    renderMovieDetail('/movies/64f000000000000000000001')

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/error temporal de red/i)).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(await screen.findByRole('heading', { name: 'Blade Runner' })).toBeInTheDocument()
  })

  it('hides "Películas similares" on 423 and keeps it hidden after the silent detector gets 200', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true

    renderMovieDetail('/movies/64f000000000000000000001')

    expect(await screen.findByRole('heading', { name: 'Blade Runner' })).toBeInTheDocument()
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /películas similares/i })).not.toBeInTheDocument()

    api.locked.recommendations = false
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.available),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /películas similares/i })).not.toBeInTheDocument()
    // El listado de reseñas de la película sigue visible
    expect(
      await screen.findByText(/7 reseñas · ordenadas por fecha más reciente/i),
    ).toBeInTheDocument()
  })

  it('shows "Tu reseña" for the active user alongside the community reviews list', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )

    renderMovieDetail('/movies/64f000000000000000000001')

    const ownReview = await screen.findByRole('article', { name: 'Tu reseña' })
    expect(within(ownReview).getByText('5/5')).toBeInTheDocument()
    expect(
      await screen.findByRole('region', { name: /reseñas de la comunidad/i }),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('notice-interactions')).not.toBeInTheDocument()
  })

  it('disables the review section and shows the interactions notice when GET /api/interactions returns 423', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )
    getFakeApi().locked.interactions = true

    renderMovieDetail('/movies/64f000000000000000000001')

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.waiting),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()
    expect(screen.queryByRole('article', { name: 'Tu reseña' })).not.toBeInTheDocument()
    // Las recomendaciones siguen funcionando con normalidad
    expect(
      await screen.findByRole('region', { name: /lista horizontal de películas similares/i }),
    ).toBeInTheDocument()
  })
})
