import { afterEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { MovieDetailPage } from './MovieDetailPage'
import { getFakeApi } from '../test/fakeApi'
import { TestProviders } from '../test/TestProviders'
import {
  TRANSLATION_TIMEOUT_MESSAGE,
  TRANSLATION_UNAVAILABLE_MESSAGE,
} from '../utils/translationErrors'

const SHORT_PLOT =
  'A blade runner must pursue and terminate four replicants who stole a ship in space.'
const FULL_PLOT =
  'In a cyberpunk vision of the future, a blade runner is forced out of retirement to hunt four replicants who returned to Earth seeking their creator.'
const FIRST_REVIEW = /^Una obra maestra visual y filosófica/
const PAGE_TWO_REVIEW = /^Técnicamente impecable/

function renderDetail(initialEntry = '/movies/64f000000000000000000001') {
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/movies/:id" element={<MovieDetailPage />} />
        </Routes>
      </MemoryRouter>
    </TestProviders>,
  )
}

function languageButton() {
  return screen.getByRole('button', { name: /^idioma/i })
}

async function chooseLanguage(user: ReturnType<typeof userEvent.setup>, label: string) {
  await user.click(languageButton())
  await user.click(screen.getByRole('option', { name: label }))
}

async function waitForPage() {
  expect(await screen.findByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()
  expect(await screen.findByText(FIRST_REVIEW)).toBeInTheDocument()
}

function reviewsRegion() {
  return screen.getByRole('region', { name: /reseñas de la comunidad/i })
}

afterEach(() => {
  vi.useRealTimers()
  window.localStorage.clear()
})

describe('MovieDetailPage · traducción', () => {
  it('translates the synopsis and visible reviews with two batch requests, and "Original" restores them', async () => {
    const user = userEvent.setup()
    const api = getFakeApi()
    renderDetail()
    await waitForPage()

    expect(languageButton()).toHaveAccessibleName('Idioma Original')
    expect(api.requestsTo('/api/ai/translate', 'POST')).toHaveLength(0)

    await chooseLanguage(user, 'Inglés')

    expect(await screen.findByText(`[en] ${SHORT_PLOT}`)).toBeInTheDocument()
    expect(screen.getByText(`[en] ${FULL_PLOT}`)).toBeInTheDocument()
    expect(screen.getByText('Sinopsis traducida al inglés por IA')).toBeInTheDocument()
    expect(await within(reviewsRegion()).findByText(/^\[en\] Una obra maestra/)).toBeInTheDocument()
    expect(within(reviewsRegion()).getByText('Reseñas traducidas al inglés por IA')).toBeInTheDocument()
    expect(screen.getByText(`[en] ${SHORT_PLOT}`)).toHaveAttribute('lang', 'en')
    expect(languageButton()).toHaveAccessibleName('Idioma Inglés')

    const requests = api.requestsTo('/api/ai/translate', 'POST')
    expect(requests).toHaveLength(2)
    const synopsis = requests.find(
      (request) => (request.body as { contentType: string }).contentType === 'synopsis',
    )!.body as Record<string, unknown>
    expect(synopsis).toEqual({
      texts: [SHORT_PLOT, FULL_PLOT],
      targetLanguage: 'en',
      contentType: 'synopsis',
      movieTitle: 'Blade Runner',
      preserveTitle: true,
    })
    const reviews = requests.find(
      (request) => (request.body as { contentType: string }).contentType === 'review',
    )!.body as { texts: string[]; targetLanguage: string }
    expect(reviews.texts).toHaveLength(5)
    expect(reviews.texts[0]).toMatch(FIRST_REVIEW)
    expect(reviews.targetLanguage).toBe('en')

    // "Original" vuelve al texto original sin pedir nada
    await chooseLanguage(user, 'Original')
    expect(screen.getByText(SHORT_PLOT)).toBeInTheDocument()
    expect(within(reviewsRegion()).getByText(FIRST_REVIEW)).toBeInTheDocument()
    expect(screen.queryByText(/traducidas? al inglés/i)).not.toBeInTheDocument()
    expect(api.requestsTo('/api/ai/translate', 'POST')).toHaveLength(2)

    // Volver al mismo idioma usa la caché del cliente
    await chooseLanguage(user, 'Inglés')
    expect(await screen.findByText(`[en] ${SHORT_PLOT}`)).toBeInTheDocument()
    expect(api.requestsTo('/api/ai/translate', 'POST')).toHaveLength(2)

    // "Ver original" de la leyenda también restaura
    await user.click(screen.getAllByRole('button', { name: 'Ver original' })[0])
    expect(screen.getByText(SHORT_PLOT)).toBeInTheDocument()
    expect(languageButton()).toHaveAccessibleName('Idioma Original')
  })

  it('translates the new reviews page when paginating with a language selected', async () => {
    const user = userEvent.setup()
    const api = getFakeApi()
    renderDetail()
    await waitForPage()

    await chooseLanguage(user, 'Portugués')
    expect(await within(reviewsRegion()).findByText(/^\[pt\] Una obra maestra/)).toBeInTheDocument()

    const nav = screen.getByRole('navigation', { name: /paginación de reseñas/i })
    await user.click(within(nav).getByRole('button', { name: /página siguiente/i }))

    expect(
      await within(reviewsRegion()).findByText(/^\[pt\] Técnicamente impecable/),
    ).toBeInTheDocument()
    expect(within(reviewsRegion()).queryByText(PAGE_TWO_REVIEW)).not.toBeInTheDocument()

    const reviewRequests = api
      .requestsTo('/api/ai/translate', 'POST')
      .filter((request) => (request.body as { contentType: string }).contentType === 'review')
    expect(reviewRequests).toHaveLength(2)
    expect((reviewRequests[1].body as { texts: string[] }).texts).toHaveLength(2)
  })

  it.each([
    {
      scenario: 'gateway timeout (503 UPSTREAM_UNAVAILABLE)',
      failWith: {
        status: 503,
        code: 'UPSTREAM_UNAVAILABLE',
        message: 'El servicio ai-service no está disponible temporalmente. Intentá nuevamente.',
      },
      expected: TRANSLATION_TIMEOUT_MESSAGE,
    },
    {
      scenario: 'ai-service 503 LLM_UNAVAILABLE',
      failWith: {
        status: 503,
        code: 'LLM_UNAVAILABLE',
        message: 'El servicio de traducción no está disponible temporalmente.',
      },
      expected: TRANSLATION_UNAVAILABLE_MESSAGE,
    },
  ])(
    'on $scenario shows a single toast and resets the dropdown to "Original"',
    async ({ failWith, expected }) => {
      const user = userEvent.setup()
      const api = getFakeApi()
      api.translate.failWith = failWith
      renderDetail()
      await waitForPage()

      await chooseLanguage(user, 'Francés')

      const toastRegion = screen.getByRole('status', { name: 'Notificaciones' })
      expect(await within(toastRegion).findByText(expected)).toBeInTheDocument()
      // Sinopsis y reseñas fallan, pero el toast no se duplica
      expect(within(toastRegion).getAllByTestId('toast')).toHaveLength(1)

      await waitFor(() => {
        expect(languageButton()).toHaveAccessibleName('Idioma Original')
      })
      expect(screen.getByText(SHORT_PLOT)).toBeInTheDocument()
      expect(within(reviewsRegion()).getByText(FIRST_REVIEW)).toBeInTheDocument()
      expect(screen.queryByText(/traducidas? al francés/i)).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: /reintentar/i })).not.toBeInTheDocument()

      // Cierre manual
      await user.click(within(toastRegion).getByRole('button', { name: 'Cerrar notificación' }))
      expect(within(toastRegion).queryByTestId('toast')).not.toBeInTheDocument()

      // Elegir de nuevo el idioma vuelve a pedir la traducción
      api.translate.failWith = null
      const before = api.requestsTo('/api/ai/translate', 'POST').length
      await chooseLanguage(user, 'Francés')
      expect(await screen.findByText(`[fr] ${SHORT_PLOT}`)).toBeInTheDocument()
      expect(api.requestsTo('/api/ai/translate', 'POST').length).toBeGreaterThan(before)
    },
  )

  it('closes the error toast automatically after about 6 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    getFakeApi().translate.failWith = {
      status: 503,
      code: 'LLM_UNAVAILABLE',
      message: 'No disponible.',
    }
    renderDetail()
    await waitForPage()

    await chooseLanguage(user, 'Alemán')
    expect(await screen.findByText(TRANSLATION_UNAVAILABLE_MESSAGE)).toBeInTheDocument()

    await vi.advanceTimersByTimeAsync(6_100)
    await waitFor(() => {
      expect(screen.queryByText(TRANSLATION_UNAVAILABLE_MESSAGE)).not.toBeInTheDocument()
    })
  })

  it('exposes an accessible, keyboard-operable language dropdown', async () => {
    const user = userEvent.setup()
    renderDetail()
    await waitForPage()

    const trigger = languageButton()
    expect(trigger).toHaveAttribute('aria-haspopup', 'listbox')
    expect(trigger).toHaveAttribute('aria-expanded', 'false')

    trigger.focus()
    await user.keyboard('{ArrowDown}')
    const listbox = screen.getByRole('listbox', { name: 'Idioma' })
    expect(trigger).toHaveAttribute('aria-expanded', 'true')
    expect(listbox).toHaveFocus()

    const options = within(listbox).getAllByRole('option')
    expect(options.map((option) => option.textContent)).toEqual([
      'Original',
      'Español',
      'Inglés',
      'Portugués',
      'Francés',
      'Alemán',
      'Italiano',
    ])
    expect(options[0]).toHaveAttribute('aria-selected', 'true')
    expect(listbox).toHaveAttribute('aria-activedescendant', options[0].id)

    await user.keyboard('{ArrowDown}')
    expect(listbox).toHaveAttribute('aria-activedescendant', options[1].id)
    await user.keyboard('{End}')
    expect(listbox).toHaveAttribute('aria-activedescendant', options[6].id)
    await user.keyboard('{Home}')
    expect(listbox).toHaveAttribute('aria-activedescendant', options[0].id)

    // Escape cierra sin cambiar y devuelve el foco al botón
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    expect(trigger).toHaveAccessibleName('Idioma Original')

    // Enter sobre la opción resaltada la elige
    await user.keyboard('{ArrowDown}{ArrowDown}{Enter}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
    expect(trigger).toHaveAccessibleName('Idioma Español')
    expect(await screen.findByText(`[es] ${SHORT_PLOT}`)).toBeInTheDocument()

    // Clic afuera cierra
    await user.click(trigger)
    expect(screen.getByRole('listbox')).toBeInTheDocument()
    await user.click(screen.getByRole('heading', { level: 1, name: 'Blade Runner' }))
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })
})
