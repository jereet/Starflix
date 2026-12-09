import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect } from 'react'
import { TopNotices } from './TopNotices'
import { ApiRequestError } from '../../api/client'
import {
  useNotifications,
  type BlockableFeature,
} from '../../context/notificationsContext'
import { FakeEventSource } from '../../test/fakeApi'
import { TestProviders } from '../../test/TestProviders'
import * as reloadModule from '../../utils/reload'

const WAITING_RECOMMENDATIONS =
  'Se está trabajando en las recomendaciones, recibirás una notificación cuando estén disponibles.'
const WAITING_INTERACTIONS =
  'Se está trabajando en la habilitación de las interacciones, recibirás una notificación cuando estén disponibles.'
const AVAILABLE_RECOMMENDATIONS =
  'Recomendaciones disponibles: recargá la página para recibir recomendaciones de películas.'
const AVAILABLE_INTERACTIONS =
  'Interacciones disponibles: recargá la página para poder dejar reseñas y valoraciones en las películas'

const stillLocked = () =>
  Promise.reject(new ApiRequestError(423, 'SYSTEM_NOT_READY', 'Bloqueado', 3600))

const BlockReporter = ({
  features,
  probe = stillLocked,
}: {
  features: BlockableFeature[]
  probe?: () => Promise<unknown>
}) => {
  const { reportBlocked } = useNotifications()
  useEffect(() => {
    for (const feature of features) {
      reportBlocked(feature, { probe, retryAfterSeconds: 3600 })
    }
  }, [features, probe, reportBlocked])
  return null
}

function renderNotices(features: BlockableFeature[], probe?: () => Promise<unknown>) {
  return render(
    <TestProviders>
      <TopNotices />
      <BlockReporter features={features} probe={probe} />
    </TestProviders>,
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('TopNotices', () => {
  it('renders nothing visible but keeps an aria-live status region when there are no waits', () => {
    renderNotices([])

    const region = screen.getByRole('status', { name: /avisos del sistema/i })
    expect(region).toHaveAttribute('aria-live', 'polite')
    expect(region).toBeEmptyDOMElement()
  })

  it('shows the exact waiting texts and replaces each one with its exact available text via SSE', async () => {
    renderNotices(['recommendations', 'interactions'])

    const region = screen.getByRole('status', { name: /avisos del sistema/i })
    expect(await screen.findByText(WAITING_RECOMMENDATIONS)).toBeInTheDocument()
    expect(screen.getByText(WAITING_INTERACTIONS)).toBeInTheDocument()
    expect(region).toContainElement(screen.getByText(WAITING_INTERACTIONS))

    // Los avisos de espera no se pueden cerrar
    expect(screen.queryByRole('button', { name: /cerrar aviso/i })).not.toBeInTheDocument()

    // Una sola conexión SSE para toda la app
    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })
    const source = FakeEventSource.open[0]

    act(() => {
      source.emit('interactions.available')
    })
    expect(screen.getByText(AVAILABLE_INTERACTIONS)).toBeInTheDocument()
    expect(screen.queryByText(WAITING_INTERACTIONS)).not.toBeInTheDocument()
    expect(screen.getByText(WAITING_RECOMMENDATIONS)).toBeInTheDocument()
    expect(FakeEventSource.open).toHaveLength(1)

    act(() => {
      source.emit('recommendations.available')
    })
    expect(screen.getByText(AVAILABLE_RECOMMENDATIONS)).toBeInTheDocument()
    expect(screen.queryByText(WAITING_RECOMMENDATIONS)).not.toBeInTheDocument()

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(0)
    })
  })

  it('offers "Recargar" on the interactions available notice and lets the user close it', async () => {
    const user = userEvent.setup()
    const reloadSpy = vi.spyOn(reloadModule, 'reloadPage').mockImplementation(() => {})

    renderNotices(['interactions'], () => Promise.resolve({ review: null }))

    // Detector silencioso: el probe responde 2xx y aparece el aviso de disponible
    expect(await screen.findByText(AVAILABLE_INTERACTIONS)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Recargar' }))
    expect(reloadSpy).toHaveBeenCalledTimes(1)

    await user.click(
      screen.getByRole('button', { name: /cerrar aviso de interacciones disponibles/i }),
    )
    expect(screen.queryByText(AVAILABLE_INTERACTIONS)).not.toBeInTheDocument()
    expect(screen.queryByText(WAITING_INTERACTIONS)).not.toBeInTheDocument()
  })

  it('offers "Recargar" on the recommendations available notice too', async () => {
    const user = userEvent.setup()
    const reloadSpy = vi.spyOn(reloadModule, 'reloadPage').mockImplementation(() => {})

    renderNotices(['recommendations'], () => Promise.resolve({ items: [] }))

    expect(await screen.findByText(AVAILABLE_RECOMMENDATIONS)).toBeInTheDocument()
    const notice = screen.getByTestId('notice-recommendations')

    await user.click(within(notice).getByRole('button', { name: 'Recargar' }))
    expect(reloadSpy).toHaveBeenCalledTimes(1)
  })

  it('shows a single "Recargar" button, on the last notice, when both features are available', async () => {
    const user = userEvent.setup()
    renderNotices(['recommendations', 'interactions'])

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })
    const source = FakeEventSource.open[0]

    // Solo recomendaciones disponible (interacciones en espera): el botón va en recomendaciones
    act(() => {
      source.emit('recommendations.available')
    })
    expect(
      within(screen.getByTestId('notice-recommendations')).getByRole('button', {
        name: 'Recargar',
      }),
    ).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Recargar' })).toHaveLength(1)

    // Ambas disponibles: un único botón, en el último aviso visible
    act(() => {
      source.emit('interactions.available')
    })
    expect(screen.getAllByRole('button', { name: 'Recargar' })).toHaveLength(1)
    expect(
      within(screen.getByTestId('notice-interactions')).getByRole('button', {
        name: 'Recargar',
      }),
    ).toBeInTheDocument()
    expect(
      within(screen.getByTestId('notice-recommendations')).queryByRole('button', {
        name: 'Recargar',
      }),
    ).not.toBeInTheDocument()

    // Al cerrar el último, el botón pasa al aviso que queda
    await user.click(
      screen.getByRole('button', { name: /cerrar aviso de interacciones disponibles/i }),
    )
    expect(
      within(screen.getByTestId('notice-recommendations')).getByRole('button', {
        name: 'Recargar',
      }),
    ).toBeInTheDocument()
  })

  it('ignores SSE events for features that were never blocked', async () => {
    renderNotices(['recommendations'])

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })
    act(() => {
      FakeEventSource.open[0].emit('interactions.available')
    })

    expect(screen.queryByText(AVAILABLE_INTERACTIONS)).not.toBeInTheDocument()
    expect(screen.getByText(WAITING_RECOMMENDATIONS)).toBeInTheDocument()
  })
})
