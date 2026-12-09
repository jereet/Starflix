import { describe, expect, it, vi, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MoviesPage } from './MoviesPage'
import * as catalogApi from '../api/catalog'
import { FIXTURE_MOVIES } from '../test/fixtures/catalog'

const LocationDisplay = () => {
  const location = useLocation()
  return <output data-testid="location-search">{location.search}</output>
}

function renderMoviesPage(initialEntry = '/movies') {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route
            path="/movies"
            element={
              <>
                <MoviesPage />
                <LocationDisplay />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('MoviesPage', () => {
  it('renders header, genre chips, first page of movies and pagination', async () => {
    const fetchSpy = vi.spyOn(catalogApi, 'fetchMovies').mockResolvedValueOnce({
      items: FIXTURE_MOVIES.slice(0, 12),
      page: 1,
      limit: catalogApi.DEFAULT_MOVIES_PAGE_SIZE,
      total: 96,
      totalPages: 2,
      hasNextPage: true,
      hasPrevPage: false,
    })

    renderMoviesPage()

    expect(
      screen.getByRole('heading', { name: /encontrá tu próxima favorita/i }),
    ).toBeInTheDocument()

    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.objectContaining({ page: 1, limit: 48 }),
      expect.anything(),
    )
    expect(screen.getByText(/página 1 de 2/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Todos' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('filters movies by search query (case-insensitive partial match) and syncs URL', async () => {
    const user = userEvent.setup()
    renderMoviesPage()

    await screen.findByRole('link', { name: /blade runner/i })

    const searchInput = screen.getByRole('searchbox', { name: /buscar películas por título/i })
    await user.type(searchInput, 'blade{Enter}')

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('?q=blade')
    })

    expect(screen.getByRole('link', { name: /blade runner/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /interstellar/i })).not.toBeInTheDocument()
    expect(screen.getByText(/1 película para “blade”/i)).toBeInTheDocument()
  })

  it('filters movies by genre chip and combines genre with search', async () => {
    const user = userEvent.setup()
    renderMoviesPage()

    await screen.findByRole('link', { name: /blade runner/i })

    const sciFiChip = screen.getByRole('button', { name: 'Ciencia Ficción' })
    await user.click(sciFiChip)

    await waitFor(() => {
      expect(sciFiChip).toHaveAttribute('aria-pressed', 'true')
      expect(screen.getByTestId('location-search')).toHaveTextContent('?genre=Sci-Fi')
    })

    expect(screen.getByRole('link', { name: /interstellar/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /the quiet town/i })).not.toBeInTheDocument()

    const searchInput = screen.getByRole('searchbox', { name: /buscar películas por título/i })
    await user.type(searchInput, 'matrix{Enter}')

    await waitFor(() => {
      expect(screen.getByRole('link', { name: /the matrix/i })).toBeInTheDocument()
      expect(screen.queryByRole('link', { name: /interstellar/i })).not.toBeInTheDocument()
    })
  })

  it('navigates between pages and resets to page 1 when changing genre', async () => {
    const user = userEvent.setup()
    vi.spyOn(catalogApi, 'fetchMovies').mockImplementation(async (params = {}) => {
      const requestedPage = params.page ?? 1
      if (params.genre) {
        return {
          items: FIXTURE_MOVIES.filter((movie) => movie.genres.includes(params.genre!)),
          page: requestedPage,
          limit: catalogApi.DEFAULT_MOVIES_PAGE_SIZE,
          total: 10,
          totalPages: 1,
          hasNextPage: false,
          hasPrevPage: false,
        }
      }
      return {
        items: requestedPage === 1 ? FIXTURE_MOVIES.slice(0, 12) : FIXTURE_MOVIES.slice(12, 24),
        page: requestedPage,
        limit: catalogApi.DEFAULT_MOVIES_PAGE_SIZE,
        total: 96,
        totalPages: 2,
        hasNextPage: requestedPage < 2,
        hasPrevPage: requestedPage > 1,
      }
    })

    renderMoviesPage()

    await screen.findByRole('link', { name: /blade runner/i })

    await user.click(screen.getByRole('button', { name: /página siguiente/i }))

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('?page=2')
      expect(screen.getByText(/página 2 de 2/i)).toBeInTheDocument()
    })
    expect(screen.getByRole('link', { name: /the godfather/i })).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Drama' }))

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('?genre=Drama')
    })
  })

  it('shows empty state when search has no matches and clears filters on action click', async () => {
    const user = userEvent.setup()
    renderMoviesPage('/movies?q=pelicula-inexistente-xyz')

    expect(await screen.findByRole('heading', { name: /no encontramos resultados/i })).toBeInTheDocument()

    const resetButtons = screen.getAllByRole('button', { name: /limpiar filtros/i })
    await user.click(resetButtons[resetButtons.length - 1])

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('')
    })
    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()
  })

  it('handles out-of-range page gracefully with option to return to page 1', async () => {
    const user = userEvent.setup()
    renderMoviesPage('/movies?page=99')

    expect(
      await screen.findByRole('heading', { name: /no hay películas en esta página/i }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /volver a la página 1/i }))

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('')
    })
    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()
  })

  it('supports multi-genre OR filtering from URL and toggling chips', async () => {
    const user = userEvent.setup()
    renderMoviesPage('/movies?genre=Action,Adventure')

    // Both Action and Adventure chips are active
    expect(await screen.findByRole('link', { name: /the dark knight/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Acción' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('button', { name: 'Aventura' })).toHaveAttribute('aria-pressed', 'true')

    // Includes Adventure-only (Spirited Away) AND Action-only (The Matrix), excludes Comedy-only (Superbad)
    expect(screen.getByRole('link', { name: /spirited away/i })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /the matrix/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /superbad/i })).not.toBeInTheDocument()
    expect(screen.getByText(/en acción o aventura/i)).toBeInTheDocument()

    // Clicking an active chip removes only that genre from the filter
    await user.click(screen.getByRole('button', { name: 'Acción' }))

    await waitFor(() => {
      expect(screen.getByTestId('location-search')).toHaveTextContent('?genre=Adventure')
    })
    expect(screen.getByRole('link', { name: /spirited away/i })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /the matrix/i })).not.toBeInTheDocument()
  })

  it('renders error state and retries when fetchMovies fails', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(catalogApi, 'fetchMovies')
      .mockRejectedValueOnce(new Error('Servicio temporalmente no disponible'))

    renderMoviesPage()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/servicio temporalmente no disponible/i)).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()
  })
})
