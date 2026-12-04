import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { HomePage } from './HomePage'
import { UserProvider } from '../context/UserProvider'
import { ACTIVE_USER_STORAGE_KEY } from '../context/userContext'
import * as catalogApi from '../api/catalog'

const LocationDisplay = () => {
  const location = useLocation()
  return (
    <output data-testid="location-full">
      {location.pathname}
      {location.search}
      {location.hash}
    </output>
  )
}

function renderHomePage() {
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
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route
              path="/"
              element={
                <>
                  <HomePage />
                  <LocationDisplay />
                </>
              }
            />
            <Route path="/movies" element={<LocationDisplay />} />
            <Route path="/movies/:slug" element={<LocationDisplay />} />
          </Routes>
        </MemoryRouter>
      </UserProvider>
    </QueryClientProvider>,
  )
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('HomePage', () => {
  it('renders hero with featured catalog movie, slug CTAs and mood genre tiles', async () => {
    renderHomePage()

    // Top-rated movie from first 5 mock movies is The Dark Knight (9.0)
    expect(
      await screen.findByRole('heading', { level: 1, name: 'The Dark Knight' }),
    ).toBeInTheDocument()

    const detailLink = screen.getByRole('link', { name: /ver ficha/i })
    expect(detailLink).toHaveAttribute('href', '/movies/the-dark-knight')

    const reviewsLink = screen.getByRole('link', { name: /ver reseñas/i })
    expect(reviewsLink).toHaveAttribute('href', '/movies/the-dark-knight#reviews')

    // Mood tiles link to the exact normalized genre filters (multi-genre OR where applicable)
    const moodSection = screen.getByRole('region', { name: /según tu estado de ánimo/i })
    expect(within(moodSection).getByRole('link', { name: /acción & aventura/i })).toHaveAttribute(
      'href',
      '/movies?genre=Action,Adventure',
    )
    expect(within(moodSection).getByRole('link', { name: /ciencia ficción/i })).toHaveAttribute(
      'href',
      '/movies?genre=Sci-Fi',
    )
    expect(within(moodSection).getByRole('link', { name: /drama & suspenso/i })).toHaveAttribute(
      'href',
      '/movies?genre=Drama,Thriller',
    )
    expect(within(moodSection).getByRole('link', { name: /comedia/i })).toHaveAttribute(
      'href',
      '/movies?genre=Comedy',
    )
  })

  it('navigates hero carousel with buttons, bar indicators and keyboard arrows', async () => {
    const user = userEvent.setup()
    renderHomePage()

    expect(
      await screen.findByRole('heading', { level: 1, name: 'The Dark Knight' }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText(/película 1 de 5/i)).toBeInTheDocument()

    // Next button -> Interstellar (8.7)
    const nextBtn = screen.getByRole('button', { name: /película siguiente/i })
    await user.click(nextBtn)

    expect(screen.getByRole('heading', { level: 1, name: 'Interstellar' })).toBeInTheDocument()
    expect(screen.getByLabelText(/película 2 de 5/i)).toBeInTheDocument()

    // Keyboard ArrowRight while focus is inside the carousel -> Parasite (8.5)
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('heading', { level: 1, name: 'Parasite' })).toBeInTheDocument()

    // Keyboard ArrowLeft -> back to Interstellar
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByRole('heading', { level: 1, name: 'Interstellar' })).toBeInTheDocument()

    // Click previous twice -> wraps around from slide 1 to slide 5 (The Quiet Town)
    const prevBtn = screen.getByRole('button', { name: /película anterior/i })
    await user.click(prevBtn)
    expect(screen.getByRole('heading', { level: 1, name: 'The Dark Knight' })).toBeInTheDocument()
    await user.click(prevBtn)
    expect(screen.getByRole('heading', { level: 1, name: 'The Quiet Town' })).toBeInTheDocument()

    // Click indicator bar for Blade Runner (slide 4)
    await user.click(screen.getByRole('button', { name: /ver destacada 4: blade runner/i }))
    expect(screen.getByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()
  })

  it('auto-advances to the next slide every 15 seconds without pausing', async () => {
    vi.useFakeTimers()
    renderHomePage()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })

    expect(screen.getByRole('heading', { level: 1, name: 'The Dark Knight' })).toBeInTheDocument()

    // Advances to slide 2 after 15 seconds
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000)
    })
    expect(screen.getByRole('heading', { level: 1, name: 'Interstellar' })).toBeInTheDocument()

    // Advances to slide 3 after another 15 seconds
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000)
    })
    expect(screen.getByRole('heading', { level: 1, name: 'Parasite' })).toBeInTheDocument()
  })

  it('renders graceful fallback hero when catalog returns no movies', async () => {
    vi.spyOn(catalogApi, 'fetchMovies').mockResolvedValueOnce({
      items: [],
      page: 1,
      limit: 5,
      total: 0,
      totalPages: 0,
      hasNextPage: false,
      hasPrevPage: false,
    })

    renderHomePage()

    expect(
      await screen.findByRole('heading', { level: 1, name: /explorá el catálogo/i }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /película siguiente/i })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /explorar catálogo/i })).toHaveAttribute(
      'href',
      '/movies',
    )
    // Genre tiles still render
    expect(screen.getByRole('heading', { name: /según tu estado de ánimo/i })).toBeInTheDocument()
  })

  it('shows error hero state with retry while keeping genre tiles usable', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(catalogApi, 'fetchMovies')
      .mockRejectedValueOnce(new Error('Catálogo temporalmente fuera de servicio'))

    renderHomePage()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/catálogo temporalmente fuera de servicio/i)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /según tu estado de ánimo/i })).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'The Dark Knight' }),
    ).toBeInTheDocument()
  })

  it('renders personalized recommendations rail excluding movies already rated by the active user', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )

    renderHomePage()

    expect(
      await screen.findByRole('heading', { name: /recomendadas para vos/i }),
    ).toBeInTheDocument()
    expect(
      screen.queryByText(/selección personalizada según tu historial/i),
    ).not.toBeInTheDocument()

    // usr_0001 already rated Blade Runner in MOCK_REVIEWS -> must be excluded from recommendations rail
    const rail = await screen.findByRole('region', {
      name: /lista horizontal de recomendadas para vos/i,
    })
    expect(within(rail).queryByRole('link', { name: /blade runner/i })).not.toBeInTheDocument()
    expect(within(rail).getAllByRole('link').length).toBeGreaterThan(0)
  })
})
