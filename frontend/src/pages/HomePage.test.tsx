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
import type { Review } from '../types/catalog'
import { FIXTURE_MOVIES } from '../test/fixtures/catalog'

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
          <Route path="/movies/:id" element={<LocationDisplay />} />
        </Routes>
      </MemoryRouter>
    </TestProviders>,
  )
}

function loginAs(id: string, displayName: string) {
  window.localStorage.setItem(ACTIVE_USER_STORAGE_KEY, JSON.stringify({ id, displayName }))
}

function positiveReview(id: string, movieId: string, rating: number, date: string): Review {
  return {
    id,
    movieId,
    userId: 'usr_0001',
    userName: 'Alice Smith',
    rating,
    comment: '',
    date,
    source: 'dataset',
  }
}

/** Títulos del carrusel en orden, leídos de los indicadores accesibles. */
function heroTitles(): string[] {
  const group = screen.getByRole('group', { name: /seleccionar película destacada/i })
  return within(group)
    .getAllByRole('button')
    .map((button) => (button.getAttribute('aria-label') ?? '').replace(/^Ver destacada \d+: /, ''))
}

function currentHeroTitle(): string {
  return screen.getByRole('heading', { level: 1 }).textContent ?? ''
}

async function waitForHero() {
  return screen.findByRole('group', { name: /^1 de 10:/ })
}

/** Recorre los 10 slides y devuelve la etiqueta visible de cada uno. */
async function collectHeroLabels(user: ReturnType<typeof userEvent.setup>): Promise<string[]> {
  const labels: string[] = []
  for (let i = 0; i < 10; i += 1) {
    labels.push(screen.getByTestId('hero-slide-label').textContent ?? '')
    await user.click(screen.getByRole('button', { name: /película siguiente/i }))
  }
  return labels
}

function sectionHeadings(): string[] {
  return screen.getAllByRole('heading', { level: 2 }).map((heading) => heading.textContent ?? '')
}

function seedPositiveReviews() {
  const api = getFakeApi()
  // usr_0001 ya calificó Blade Runner con 5★ (2025-11-18) en los fixtures.
  api.reviews.push(
    positiveReview('64f1000000000000000000a1', '64f000000000000000000007', 5, '2026-01-10T00:00:00Z'), // Inception
    positiveReview('64f1000000000000000000a2', '64f000000000000000000005', 5, '2024-01-01T00:00:00Z'), // The Dark Knight
    positiveReview('64f1000000000000000000a3', '64f000000000000000000003', 4, '2026-02-01T00:00:00Z'), // Interstellar
    positiveReview('64f1000000000000000000a4', '64f000000000000000000004', 3, '2026-03-01T00:00:00Z'), // Parasite
  )
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('HomePage sin usuario activo', () => {
  it('muestra solo el carrusel con 10 populares aclamadas, sin indicador numérico ni rieles', async () => {
    renderHomePage()

    await waitForHero()
    const titles = heroTitles()
    expect(titles).toHaveLength(10)
    expect(new Set(titles).size).toBe(10)
    expect(screen.getByTestId('hero-slide-label')).toHaveTextContent('Aclamada por Starflix')

    // Sin indicador "01 / 10"
    expect(screen.queryByText(/^0?1$/)).not.toBeInTheDocument()
    expect(screen.queryByText(/\/\s*10/)).not.toBeInTheDocument()

    // Se piden más populares de las que se muestran, sin userId
    const [popularRequest] = getFakeApi().requestsTo('/api/recommendations')
    expect(popularRequest.search.get('limit')).toBe('30')
    expect(popularRequest.search.has('userId')).toBe(false)

    // Sin rieles de recomendaciones; la sección de géneros se mantiene
    expect(sectionHeadings()).toEqual(['Según tu estado de ánimo'])
    expect(getFakeApi().requestsTo('/api/movies')).toHaveLength(0)

    const title = currentHeroTitle()
    const heroMovieId = FIXTURE_MOVIES.find((movie) => movie.title === title)?.id
    expect(screen.getByRole('link', { name: /ver ficha/i })).toHaveAttribute(
      'href',
      `/movies/${heroMovieId}`,
    )
    expect(screen.getByRole('link', { name: /ver reseñas/i })).toHaveAttribute(
      'href',
      `/movies/${heroMovieId}#reviews`,
    )

    const moodSection = screen.getByRole('region', { name: /según tu estado de ánimo/i })
    expect(within(moodSection).getByRole('link', { name: /acción & aventura/i })).toHaveAttribute(
      'href',
      '/movies?genre=Action,Adventure',
    )
    expect(within(moodSection).getByRole('link', { name: /comedia/i })).toHaveAttribute(
      'href',
      '/movies?genre=Comedy',
    )
  })

  it('sortea el orden de las populares en cada carga de página', async () => {
    vi.spyOn(Math, 'random').mockReturnValue(0.11)
    const first = renderHomePage()
    await waitForHero()
    const firstOrder = heroTitles()
    first.unmount()

    vi.spyOn(Math, 'random').mockReturnValue(0.83)
    renderHomePage()
    await waitForHero()
    const secondOrder = heroTitles()

    expect(secondOrder).toHaveLength(10)
    expect(secondOrder).not.toEqual(firstOrder)
  })

  it('navega el carrusel con botones, indicadores y flechas del teclado', async () => {
    const user = userEvent.setup()
    renderHomePage()

    await waitForHero()
    const titles = heroTitles()
    expect(currentHeroTitle()).toBe(titles[0])

    await user.click(screen.getByRole('button', { name: /película siguiente/i }))
    expect(currentHeroTitle()).toBe(titles[1])
    expect(screen.getByRole('group', { name: /^2 de 10:/ })).toBeInTheDocument()

    await user.keyboard('{ArrowRight}')
    expect(currentHeroTitle()).toBe(titles[2])

    await user.keyboard('{ArrowLeft}')
    expect(currentHeroTitle()).toBe(titles[1])

    const prevBtn = screen.getByRole('button', { name: /película anterior/i })
    await user.click(prevBtn)
    await user.click(prevBtn)
    expect(currentHeroTitle()).toBe(titles[9])

    await user.click(screen.getByRole('button', { name: new RegExp(`ver destacada 4: `, 'i') }))
    expect(currentHeroTitle()).toBe(titles[3])
    expect(
      screen.getByRole('button', { name: new RegExp(`ver destacada 4: `, 'i') }),
    ).toHaveAttribute('aria-current', 'true')
  })

  it('avanza solo al siguiente slide cada 15 segundos', async () => {
    vi.useFakeTimers()
    renderHomePage()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(0)
    })
    expect(screen.getByRole('group', { name: /^1 de 10:/ })).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000)
    })
    expect(screen.getByRole('group', { name: /^2 de 10:/ })).toBeInTheDocument()

    await act(async () => {
      await vi.advanceTimersByTimeAsync(15_000)
    })
    expect(screen.getByRole('group', { name: /^3 de 10:/ })).toBeInTheDocument()
  })

  it('no avanza solo con prefers-reduced-motion', async () => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn((query: string) => ({
        matches: query.includes('prefers-reduced-motion'),
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    )
    vi.useFakeTimers()
    try {
      renderHomePage()

      await act(async () => {
        await vi.advanceTimersByTimeAsync(0)
      })
      expect(screen.getByRole('group', { name: /^1 de 10:/ })).toBeInTheDocument()

      await act(async () => {
        await vi.advanceTimersByTimeAsync(45_000)
      })
      expect(screen.getByRole('group', { name: /^1 de 10:/ })).toBeInTheDocument()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('no muestra avisos cuando todo responde 200 en la carga inicial', async () => {
    renderHomePage()

    await waitForHero()
    expect(screen.queryByTestId('notice-recommendations')).not.toBeInTheDocument()
    expect(screen.queryByTestId('notice-interactions')).not.toBeInTheDocument()
    expect(FakeEventSource.instances).toHaveLength(0)
  })
})

describe('HomePage con usuario activo', () => {
  it('arma el carrusel con los tres motivos y ordena las secciones', async () => {
    const user = userEvent.setup()
    seedPositiveReviews()
    loginAs('usr_0001', 'Alice Smith')

    renderHomePage()

    await waitForHero()
    const titles = heroTitles()
    expect(titles).toHaveLength(10)
    expect(new Set(titles).size).toBe(10)

    const labels = await collectHeroLabels(user)
    expect(labels.filter((label) => label === 'Recomendada para vos')).toHaveLength(4)
    expect(labels.filter((label) => label.startsWith('Porque te gustó '))).toHaveLength(3)
    expect(labels.filter((label) => label === 'Aclamada por Starflix')).toHaveLength(3)
    // Intercaladas: personalizada, porque te gustó, aclamada…
    expect(labels[0]).toBe('Recomendada para vos')
    expect(labels[1]).toMatch(/^Porque te gustó /)
    expect(labels[2]).toBe('Aclamada por Starflix')

    // 5★ primero y más recientes: Inception, Blade Runner, The Dark Knight (Interstellar 4★ queda afuera)
    await screen.findByRole('region', { name: /lista horizontal de porque te gustó the dark knight/i })
    expect(sectionHeadings()).toEqual([
      'Recomendados para vos',
      'Aclamadas por Starflix',
      'Porque te gustó Inception',
      'Porque te gustó Blade Runner',
      'Porque te gustó The Dark Knight',
      'Según tu estado de ánimo',
    ])

    const [reviewsRequest] = getFakeApi().requestsTo('/api/users/usr_0001/reviews')
    expect(reviewsRequest.search.get('minRating')).toBe('4')
    expect(getFakeApi().requestsTo('/api/recommendations').some((r) => r.search.get('userId') === 'usr_0001')).toBe(true)

    // Las personalizadas excluyen lo ya calificado
    const personalRail = screen.getByRole('region', {
      name: /lista horizontal de recomendados para vos/i,
    })
    expect(within(personalRail).queryByRole('link', { name: /blade runner/i })).not.toBeInTheDocument()
  })

  it('no muestra rieles "Porque te gustó" si el usuario no tiene reseñas positivas', async () => {
    const user = userEvent.setup()
    loginAs('usr_0031', 'Usuario 31') // solo calificó Blade Runner con 3★

    renderHomePage()

    await waitForHero()
    expect(heroTitles()).toHaveLength(10)
    const labels = await collectHeroLabels(user)
    expect(labels.some((label) => label.startsWith('Porque te gustó'))).toBe(false)
    expect(labels.filter((label) => label === 'Recomendada para vos')).toHaveLength(7)

    await screen.findByRole('region', { name: /lista horizontal de aclamadas por starflix/i })
    expect(sectionHeadings()).toEqual([
      'Recomendados para vos',
      'Aclamadas por Starflix',
      'Según tu estado de ánimo',
    ])
    expect(getFakeApi().requestsTo('/api/movies/64f000000000000000000001/similar')).toHaveLength(0)
  })
})

describe('HomePage con recomendaciones en 423', () => {
  it('sin usuario: el carrusel usa el catálogo con etiqueta neutra y se activa el aviso', async () => {
    const api = getFakeApi()
    api.locked.recommendations = true

    renderHomePage()

    expect(await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).toBeInTheDocument()
    await waitForHero()
    expect(heroTitles()).toHaveLength(10)
    expect(screen.getByTestId('hero-slide-label')).toHaveTextContent('Tu próxima obsesión')
    expect(api.requestsTo('/api/movies').length).toBeGreaterThanOrEqual(1)
    expect(sectionHeadings()).toEqual(['Según tu estado de ánimo'])
  })

  it('con usuario: carrusel de catálogo, rieles ocultos y siguen ocultos tras el aviso de disponible', async () => {
    seedPositiveReviews()
    const api = getFakeApi()
    api.locked.recommendations = true
    loginAs('usr_0001', 'Alice Smith')

    renderHomePage()

    expect(await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).toBeInTheDocument()
    await waitForHero()
    expect(heroTitles()).toHaveLength(10)
    expect(screen.getByTestId('hero-slide-label')).toHaveTextContent('Tu próxima obsesión')
    expect(sectionHeadings()).toEqual(['Según tu estado de ánimo'])

    // El detector silencioso reintenta mientras siga en 423
    await waitFor(() => {
      expect(api.requestsTo('/api/recommendations').length).toBeGreaterThanOrEqual(2)
    })

    api.locked.recommendations = false

    expect(await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.available)).toBeInTheDocument()
    expect(screen.queryByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).not.toBeInTheDocument()

    // Solo aviso: ni los rieles ni el carrusel cambian hasta recargar
    expect(sectionHeadings()).toEqual(['Según tu estado de ánimo'])
    expect(screen.getByTestId('hero-slide-label')).toHaveTextContent('Tu próxima obsesión')

    // El detector se detiene al recibir 200
    const callsAfterRecovery = api.requestsTo('/api/recommendations').length
    await new Promise((resolve) => setTimeout(resolve, 120))
    expect(api.requestsTo('/api/recommendations')).toHaveLength(callsAfterRecovery)
  })

  it('muestra el aviso de disponible al llegar el evento SSE y permite cerrarlo', async () => {
    const user = userEvent.setup()
    const api = getFakeApi()
    api.locked.recommendations = true
    api.retryAfter = '3600'
    loginAs('usr_0001', 'Alice Smith')

    renderHomePage()

    expect(await screen.findByText(FEATURE_NOTICE_TEXTS.recommendations.waiting)).toBeInTheDocument()

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(1)
    })
    expect(FakeEventSource.open[0].url).toBe('/api/events')

    act(() => {
      FakeEventSource.open[0].emit('recommendations.available', { dataVersion: 'v2' })
    })

    expect(screen.getByText(FEATURE_NOTICE_TEXTS.recommendations.available)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /recomendados para vos/i })).not.toBeInTheDocument()

    await waitFor(() => {
      expect(FakeEventSource.open).toHaveLength(0)
    })

    await user.click(
      screen.getByRole('button', { name: /cerrar aviso de recomendaciones disponibles/i }),
    )
    expect(screen.queryByText(FEATURE_NOTICE_TEXTS.recommendations.available)).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /aclamadas por starflix/i })).not.toBeInTheDocument()
  })

  it('muestra la bienvenida si el catálogo de respaldo viene vacío', async () => {
    getFakeApi().locked.recommendations = true
    vi.spyOn(catalogApi, 'fetchMovies').mockResolvedValue({
      items: [],
      page: 1,
      limit: 30,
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
    expect(screen.getByRole('heading', { name: /según tu estado de ánimo/i })).toBeInTheDocument()
  })

  it('muestra error con reintento si el catálogo de respaldo falla', async () => {
    const user = userEvent.setup()
    getFakeApi().locked.recommendations = true
    const spy = vi
      .spyOn(catalogApi, 'fetchMovies')
      .mockRejectedValueOnce(new Error('Catálogo temporalmente fuera de servicio'))

    renderHomePage()

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/catálogo temporalmente fuera de servicio/i)).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /según tu estado de ánimo/i })).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    await waitForHero()
    expect(heroTitles()).toHaveLength(10)
  })
})
