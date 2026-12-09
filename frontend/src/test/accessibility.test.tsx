import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import axe from 'axe-core'
import { AppShell } from '../components/layout/AppShell'
import { ACTIVE_USER_STORAGE_KEY } from '../context/userContext'
import { FEATURE_NOTICE_TEXTS } from '../context/notificationsContext'
import { HomePage } from '../pages/HomePage'
import { MoviesPage } from '../pages/MoviesPage'
import { MovieDetailPage } from '../pages/MovieDetailPage'
import { AuditPage } from '../pages/AuditPage'
import { getFakeApi } from './fakeApi'
import { TestProviders } from './TestProviders'

function renderFullApp(initialEntry: string) {
  return render(
    <TestProviders>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route index element={<HomePage />} />
            <Route path="movies" element={<MoviesPage />} />
            <Route path="movies/:id" element={<MovieDetailPage />} />
            <Route path="audit" element={<AuditPage />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </TestProviders>,
  )
}

async function runAxeAudit(container: HTMLElement) {
  // jsdom does not implement HTMLCanvasElement for pixel color-contrast computation,
  // so we disable only color-contrast in jsdom while keeping every other WCAG 2.1 AA rule enabled.
  const results = await axe.run(container, {
    rules: {
      'color-contrast': { enabled: false },
    },
  })

  const formattedViolations = results.violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    description: v.description,
    nodes: v.nodes.map((n) => ({ html: n.html, summary: n.failureSummary })),
  }))

  expect(formattedViolations).toEqual([])
}

beforeEach(() => {
  window.localStorage.clear()
})

afterEach(() => {
  window.localStorage.clear()
})

describe('WCAG / axe-core Accessibility Audit', () => {
  it('has zero axe violations on / (HomePage with Header, HeroCarousel, MovieRail, GenreTiles, Footer)', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )
    const { container } = renderFullApp('/')

    expect(await screen.findByRole('group', { name: /^1 de 10:/ })).toBeInTheDocument()
    expect(
      await screen.findByRole('region', { name: /lista horizontal de recomendados para vos/i }),
    ).toBeInTheDocument()
    expect(
      await screen.findByRole('region', {
        name: /lista horizontal de porque te gustó blade runner/i,
      }),
    ).toBeInTheDocument()

    await runAxeAudit(container)
    // La home completa (carrusel + 3 rieles) hace más lenta la auditoría bajo carga paralela.
  }, 15_000)

  it('has zero axe violations on / with UserMenu dialog open', async () => {
    const user = userEvent.setup()
    const { container } = renderFullApp('/')

    await screen.findByRole('group', { name: /^1 de 10:/ })
    await user.click(screen.getByRole('button', { name: /elegir identidad de usuario/i }))
    await screen.findByRole('option', { name: /usr_0001/i })

    await runAxeAudit(container)
  })

  it('has zero axe violations on /movies (MoviesPage)', async () => {
    const { container } = renderFullApp('/movies')

    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()

    await runAxeAudit(container)
  })

  it('has zero axe violations on the movie detail (MovieDetailPage with active ReviewForm and Similar rail)', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )

    const { container } = renderFullApp('/movies/64f000000000000000000001')

    expect(await screen.findByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()
    expect(
      await screen.findByRole('region', { name: /lista horizontal de películas similares/i }),
    ).toBeInTheDocument()
    expect(
      await screen.findByText(/7 reseñas · ordenadas por fecha más reciente/i),
    ).toBeInTheDocument()

    await runAxeAudit(container)
  })

  it('has zero axe violations on the movie detail with translated content and the language dropdown open', async () => {
    const user = userEvent.setup()
    const { container } = renderFullApp('/movies/64f000000000000000000001')

    expect(await screen.findByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^idioma/i }))
    await user.click(screen.getByRole('option', { name: 'Inglés' }))
    expect(await screen.findByText('Sinopsis traducida al inglés por IA')).toBeInTheDocument()
    expect(await screen.findByText('Reseñas traducidas al inglés por IA')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^idioma/i }))
    expect(screen.getByRole('listbox', { name: 'Idioma' })).toBeInTheDocument()

    await runAxeAudit(container)
  })

  it('has zero axe violations with a translation error toast visible', async () => {
    const user = userEvent.setup()
    getFakeApi().translate.failWith = {
      status: 503,
      code: 'LLM_UNAVAILABLE',
      message: 'No disponible.',
    }
    const { container } = renderFullApp('/movies/64f000000000000000000001')

    expect(await screen.findByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /^idioma/i }))
    await user.click(screen.getByRole('option', { name: 'Italiano' }))
    expect(
      await screen.findByText('El servicio de traducción no está disponible en este momento.'),
    ).toBeInTheDocument()

    await runAxeAudit(container.ownerDocument.body)
  })

  it('has zero axe violations on /audit (AuditPage)', async () => {
    const { container } = renderFullApp('/audit')

    expect(await screen.findByRole('table')).toBeInTheDocument()

    await runAxeAudit(container)
  })

  it('allows completing the core user flow using keyboard only', async () => {
    const user = userEvent.setup()
    renderFullApp('/')

    await screen.findByRole('group', { name: /^1 de 10:/ })

    // 1. First Tab reaches the skip link "Saltar al contenido"
    await user.tab()
    const skipLink = screen.getByRole('link', { name: /saltar al contenido/i })
    expect(skipLink).toHaveFocus()
    expect(skipLink).toHaveAttribute('href', '#main-content')

    // 2. Focus UserMenu trigger and select usr_0001 with keyboard only
    const userTrigger = screen.getByRole('button', { name: /elegir identidad de usuario/i })
    userTrigger.focus()
    await user.keyboard('{Enter}')
    await screen.findByRole('option', { name: /usr_0001/i })
    await user.keyboard('{Enter}')
    expect(screen.getByText('usr_0001')).toBeInTheDocument()

    // 3. Navigate to /movies via keyboard on header link
    const moviesNavLink = screen.getByRole('link', { name: /^películas$/i })
    moviesNavLink.focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByRole('link', { name: /blade runner/i })).toBeInTheDocument()

    // 4. Filter by genre chip via keyboard and open Blade Runner detail via keyboard
    const sciFiChip = screen.getByRole('button', { name: 'Ciencia Ficción' })
    sciFiChip.focus()
    await user.keyboard('{Enter}')
    expect(sciFiChip).toHaveAttribute('aria-pressed', 'true')

    const bladeRunnerCard = await screen.findByRole('link', { name: /blade runner/i })
    bladeRunnerCard.focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByRole('heading', { level: 1, name: 'Blade Runner' })).toBeInTheDocument()

    // 5. Rate movie using keyboard arrows on star radiogroup and submit review
    const star1 = await screen.findByRole('radio', { name: /1 estrella/i })
    star1.focus()
    await user.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}')
    expect(screen.getByRole('radio', { name: /4 estrellas/i })).toHaveAttribute(
      'aria-checked',
      'true',
    )

    const submitBtn = screen.getByRole('button', { name: /enviar reseña/i })
    submitBtn.focus()
    await user.keyboard('{Enter}')

    expect(
      await screen.findByText('¡Listo! Tu reseña se envió correctamente.'),
    ).toBeInTheDocument()
  })

  it('has zero axe violations with waiting notices and a disabled review section (423)', async () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )
    getFakeApi().locked.recommendations = true
    getFakeApi().locked.interactions = true

    const { container } = renderFullApp('/movies/64f000000000000000000001')

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting),
    ).toBeInTheDocument()
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.waiting),
    ).toBeInTheDocument()

    await runAxeAudit(container)
  })
})
