import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { HomePage } from './HomePage'
import { TopNotices } from '../components/layout/TopNotices'
import { ACTIVE_USER_STORAGE_KEY } from '../context/userContext'
import { FEATURE_NOTICE_TEXTS } from '../context/notificationsContext'
import * as catalogApi from '../api/catalog'
import { FakeEventSource, getFakeApi } from '../test/fakeApi'
import { TestProviders } from '../test/TestProviders'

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
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={['/']}>
        <TopNotices />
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
    </TestProviders>,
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

    // Top-rated movie from first 5 fixture movies is The Dark Knight (9.0)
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
    // El hero usa siempre el rótulo neutro, haya o no usuario activo
    expect((await screen.findAllByText('TU PRÓXIMA OBSESIÓN')).length).toBeGreaterThan(0)
    expect(screen.queryByText('RECOMENDADO PARA VOS')).not.toBeInTheDocument()

    // usr_0001 already rated Blade Runner in the fixtures -> must be excluded from recommendations rail
    const rail = await screen.findByRole('region', {
      name: /lista horizontal de recomendadas para vos/i,
    })
    expect(within(rail).queryByRole('link', { name: /blade runner/i })).not.toBeInTheDocument()
    expect(within(rail).getAllByRole('link').length).toBeGreaterThan(0)
  })

  it('shows no notices when every section responds 200 on initial load', async () => {
    renderHomePage()

    expect(
      await screen.findByRole('region', { name: /lista horizontal de recomendadas para vos/i }),
    ).toBeInTheDocument()
    expect(screen.queryByTestId('notice-recommendations')).not.toBeInTheDocument()
    expect(screen.queryByTestId('notice-interactions')).not.toBeInTheDocument()
    expect(FakeEventSource.instances).toHaveLength(0)
  })

  it('hides the recommendations rail on 423, shows the waiting notice and keeps the rail hidden after the silent detector gets 200', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true

    renderHomePage()

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /recomendadas para vos/i })).not.toBeInTheDocument()

    // El detector silencioso reintenta mientras siga en 423
    await waitFor(() => {
      expect(api.requestsTo('/api/recommendations').length).toBeGreaterThanOrEqual(2)
    })

    api.locked.recommendations = false

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.available),
    ).toBeInTheDocument()
    expect(
      screen.queryByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).not.toBeInTheDocument()

    // Solo aviso: el riel no reaparece ni cambia el layout
    expect(screen.queryByRole('heading', { name: /recomendadas para vos/i })).not.toBeInTheDocument()
    expect(
      screen.queryByRole('region', { name: /lista horizontal de recomendadas para vos/i }),
    ).not.toBeInTheDocument()

    // El detector se detiene al recibir 200
    const callsAfterRecovery = api.requestsTo('/api/recommendations').length
    await new Promise((resolve) => setTimeout(resolve, 120))
    expect(api.requestsTo('/api/recommendations')).toHaveLength(callsAfterRecovery)
  })

  it('shows the available notice when the SSE event arrives and lets the user dismiss it', async () => {
    const user = userEvent.setup()
    const api = getFakeApi()
    api.locked.recommendations = true
    api.retryAfter = '3600'

    renderHomePage()

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })
    expect(FakeEventSource.open[0].url).toBe('/api/events')

    act(() => {
      FakeEventSource.open[0].emit('recommendations.available', { dataVersion: 'v2' })
    })

    expect(screen.getByText(FEATURE_NOTICE_TEXTS.recommendations.available)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /recomendadas para vos/i })).not.toBeInTheDocument()

    // Sin esperas activas se cierra la conexión SSE
    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(0)
    })

    await user.click(
      screen.getByRole('button', { name: /cerrar aviso de recomendaciones disponibles/i }),
    )
    expect(
      screen.queryByText(FEATURE_NOTICE_TEXTS.recommendations.available),
    ).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /recomendadas para vos/i })).not.toBeInTheDocument()
  })
})
