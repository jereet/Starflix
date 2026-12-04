import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StatusBanner } from './StatusBanner'
import { SystemStatusProvider } from '../../context/SystemStatusProvider'
import { useSystemStatus } from '../../context/systemStatusContext'
import { UserProvider } from '../../context/UserProvider'
import { ACTIVE_USER_STORAGE_KEY } from '../../context/userContext'
import { ReviewForm } from '../movies/ReviewForm'
import { MovieRail } from '../movies/MovieRail'
import * as systemApi from '../../api/system'
import { buildMockSystemStatus, resetMockSystemStatus } from '../../mocks/system'
import { MOCK_MOVIES } from '../../mocks/catalog'

const ConnectedControlsHarness = () => {
  const { features, disabledReasons } = useSystemStatus()
  return (
    <>
      <MovieRail
        title="Recomendadas para vos"
        movies={MOCK_MOVIES.slice(0, 3)}
        isPending={false}
        isError={false}
        disabled={!features.recommendations}
        disabledReason={disabledReasons.recommendations || undefined}
      />
      <ReviewForm
        movieId="64f000000000000000000001"
        movieTitle="Blade Runner"
        disabled={!features.interactions}
        disabledReason={disabledReasons.interactions || undefined}
      />
    </>
  )
}

function renderStatusHarness(pollIntervalMs = 50) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <SystemStatusProvider pollIntervalMs={pollIntervalMs}>
        <UserProvider>
          <MemoryRouter>
            <StatusBanner />
            <ConnectedControlsHarness />
          </MemoryRouter>
        </UserProvider>
      </SystemStatusProvider>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  window.localStorage.clear()
  resetMockSystemStatus()
  window.localStorage.setItem(
    ACTIVE_USER_STORAGE_KEY,
    JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
  )
})

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
  resetMockSystemStatus()
})

describe('StatusBanner & SystemStatusProvider', () => {
  it('polls through curating -> indexing -> ready, announces with aria-live and unlocks controls automatically', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(systemApi, 'fetchSystemStatus')
      .mockResolvedValueOnce(buildMockSystemStatus('curating'))
      .mockResolvedValueOnce(buildMockSystemStatus('indexing'))
      .mockResolvedValue(buildMockSystemStatus('ready'))

    renderStatusHarness(60)

    // 1. Curating state: banner announces via aria-live and controls are locked
    expect(await screen.findByText(/curación del catálogo en curso/i)).toBeInTheDocument()
    const liveRegion = screen.getByText(/curación del catálogo en curso/i).closest('[aria-live="polite"]')
    expect(liveRegion).not.toBeNull()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()
    expect(screen.getByText(/recomendaciones temporalmente deshabilitadas/i)).toBeInTheDocument()

    // 2. Indexing state arrives via polling without reload
    expect(
      await screen.findByText(/catálogo curado · preparando recomendaciones/i),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()

    // 3. Ready state arrives via polling: banner confirms, controls unlock automatically
    expect(await screen.findByText(/sistema operativo/i)).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeEnabled()
      expect(screen.getByRole('link', { name: /blade runner/i })).toBeInTheDocument()
    })

    // 4. Polling stops once ready
    const callsWhenReady = spy.mock.calls.length
    await new Promise((resolve) => setTimeout(resolve, 180))
    expect(spy.mock.calls.length).toBe(callsWhenReady)

    // 5. Ready confirmation notice can be dismissed
    await user.click(screen.getByRole('button', { name: /cerrar aviso de sistema operativo/i }))
    expect(screen.queryByText(/sistema operativo/i)).not.toBeInTheDocument()
  })

  it('stays hidden and keeps all controls enabled on warm start (initial ready)', async () => {
    const spy = vi
      .spyOn(systemApi, 'fetchSystemStatus')
      .mockResolvedValue(buildMockSystemStatus('ready'))

    renderStatusHarness(50)

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeEnabled()
      expect(screen.getByRole('link', { name: /blade runner/i })).toBeInTheDocument()
    })

    expect(screen.queryByText(/curación del catálogo en curso/i)).not.toBeInTheDocument()
    expect(screen.queryByText(/sistema operativo/i)).not.toBeInTheDocument()

    // No repeated polling on warm start
    await new Promise((resolve) => setTimeout(resolve, 150))
    expect(spy).toHaveBeenCalledTimes(1)
  })

  it('shows degraded banner with retry button and recovers when ready', async () => {
    const user = userEvent.setup()
    vi.spyOn(systemApi, 'fetchSystemStatus')
      .mockResolvedValueOnce(buildMockSystemStatus('degraded'))
      .mockResolvedValue(buildMockSystemStatus('ready'))

    renderStatusHarness(5_000)

    expect(await screen.findByText(/sistema en modo degradado/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()

    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    expect(await screen.findByText(/sistema operativo/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeEnabled()
  })
})
