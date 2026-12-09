import { describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './AppShell'
import { FEATURE_NOTICE_TEXTS } from '../../context/notificationsContext'
import {
  PROBE_MOVIE_ID,
  PROBE_USER_ID,
} from '../../hooks/useFeatureAvailabilityProbe'
import { HomePage } from '../../pages/HomePage'
import { MoviesPage } from '../../pages/MoviesPage'
import { FakeEventSource, getFakeApi } from '../../test/fakeApi'
import { TestProviders } from '../../test/TestProviders'

function renderApp(initialEntry: string) {
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route index element={<HomePage />} />
            <Route path="movies" element={<MoviesPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </TestProviders>,
  )
}

describe('AppShell — sonda global de disponibilidad', () => {
  it('shows both waiting notices on /movies even though the page never calls those endpoints', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true
    api.locked.interactions = true

    renderApp('/movies')

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.waiting),
    ).toBeInTheDocument()

    // Recomendaciones sin userId (populares) e interacciones con ids fijos de formato válido
    const [recommendationsProbe] = api.requestsTo('/api/recommendations')
    expect(recommendationsProbe.search.has('userId')).toBe(false)
    const [interactionsProbe] = api.requestsTo('/api/interactions', 'GET')
    expect(interactionsProbe.search.get('movieId')).toBe(PROBE_MOVIE_ID)
    expect(interactionsProbe.search.get('userId')).toBe(PROBE_USER_ID)

    // Una sola conexión SSE para ambas esperas
    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })

    // El detector silencioso reintenta la sonda y avisa cuando se habilita
    api.locked.interactions = false
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.available),
    ).toBeInTheDocument()
    expect(screen.getByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).toBeInTheDocument()
  })

  it('shows no notices when both features respond 200', async () => {
    const api = getFakeApi()
    renderApp('/movies')

    await waitFor(() => {
      expect(api.requestsTo('/api/recommendations')).toHaveLength(1)
      expect(api.requestsTo('/api/interactions', 'GET')).toHaveLength(1)
    })
    expect(screen.getByRole('status', { name: /avisos del sistema/i })).toBeEmptyDOMElement()
    expect(FakeEventSource.open).toHaveLength(0)
  })

  it('ignores network errors from the probe', async () => {
    const fakeFetch = getFakeApi().fetch as unknown as typeof fetch
    const networkFailure = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/recommendations') || url.includes('/interactions')) {
        throw new TypeError('Failed to fetch')
      }
      return fakeFetch(input, init)
    })
    vi.stubGlobal('fetch', networkFailure)

    renderApp('/movies')

    await waitFor(() => {
      const probed = networkFailure.mock.calls.map(([input]) => String(input))
      expect(probed.some((url) => url.includes('/recommendations'))).toBe(true)
      expect(probed.some((url) => url.includes('/interactions'))).toBe(true)
    })
    expect(screen.getByRole('status', { name: /avisos del sistema/i })).toBeEmptyDOMElement()
  })

  it('does not duplicate the notice when the page also receives a 423', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true

    renderApp('/')

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()
    await waitFor(() => {
      // Sonda global + riel de la home
      expect(api.requestsTo('/api/recommendations').length).toBeGreaterThanOrEqual(2)
    })
    expect(screen.getAllByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).toHaveLength(1)
    expect(screen.queryByRole('heading', { name: 'Aclamadas por Starflix' })).not.toBeInTheDocument()
  })
})
