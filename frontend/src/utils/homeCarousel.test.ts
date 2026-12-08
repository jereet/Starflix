import { describe, expect, it } from 'vitest'
import { FIXTURE_MOVIES } from '../test/fixtures/catalog'
import {
  buildAcclaimedHero,
  buildCatalogHero,
  buildPersonalizedHero,
  createSeededRandom,
  heroSlideLabel,
  pickRandom,
} from './homeCarousel'

const movies = FIXTURE_MOVIES

describe('homeCarousel', () => {
  it('pickRandom es determinístico por semilla y no repite', () => {
    const a = pickRandom(movies, 10, createSeededRandom(42)).map((m) => m.id)
    const b = pickRandom(movies, 10, createSeededRandom(42)).map((m) => m.id)
    const c = pickRandom(movies, 10, createSeededRandom(7)).map((m) => m.id)
    expect(a).toEqual(b)
    expect(a).not.toEqual(c)
    expect(new Set(a).size).toBe(10)
  })

  it('reparte 4 personalizadas, 3 "porque te gustó" y 3 aclamadas, intercaladas y sin duplicados', () => {
    const slides = buildPersonalizedHero({
      personalized: movies.slice(0, 8),
      because: [
        { sourceTitle: 'Alien', movies: [movies[0], movies[8], movies[9]] },
        { sourceTitle: 'Heat', movies: [movies[10], movies[11]] },
      ],
      acclaimed: [movies[1], movies[12], movies[13], movies[14]],
    })

    expect(slides).toHaveLength(10)
    expect(new Set(slides.map((s) => s.movie.id)).size).toBe(10)
    expect(slides.map((s) => s.reason.kind)).toEqual([
      'personalized',
      'because',
      'acclaimed',
      'personalized',
      'because',
      'acclaimed',
      'personalized',
      'because',
      'acclaimed',
      'personalized',
    ])
    // movies[0] ya es personalizada: "porque te gustó" salta al siguiente y alterna fuentes
    expect(slides[1]).toMatchObject({ movie: movies[10], reason: { sourceTitle: 'Heat' } })
    expect(slides[4]).toMatchObject({ movie: movies[8], reason: { sourceTitle: 'Alien' } })
    // movies[1] ya es personalizada: aclamadas arranca en movies[12]
    expect(slides[2].movie).toBe(movies[12])
  })

  it('completa con las otras fuentes si alguna no alcanza', () => {
    const slides = buildPersonalizedHero({
      personalized: movies.slice(0, 2),
      because: [],
      acclaimed: movies.slice(10, 28),
    })
    expect(slides).toHaveLength(10)
    expect(slides.filter((s) => s.reason.kind === 'personalized')).toHaveLength(2)
    expect(slides.filter((s) => s.reason.kind === 'acclaimed')).toHaveLength(8)
  })

  it('etiquetas por motivo y slides de populares y catálogo', () => {
    expect(heroSlideLabel({ kind: 'personalized' })).toBe('Recomendada para vos')
    expect(heroSlideLabel({ kind: 'because', sourceTitle: 'Alien' })).toBe('Porque te gustó Alien')
    expect(heroSlideLabel({ kind: 'acclaimed' })).toBe('Aclamada por Starflix')
    expect(heroSlideLabel({ kind: 'catalog' })).toBeNull()

    const acclaimed = buildAcclaimedHero(movies, createSeededRandom(1))
    expect(acclaimed).toHaveLength(10)
    expect(acclaimed.every((s) => s.reason.kind === 'acclaimed')).toBe(true)

    const withPosters = movies.map((m, i) => ({ ...m, poster: i < 12 ? `https://p/${i}.jpg` : null }))
    const catalog = buildCatalogHero(withPosters, createSeededRandom(1))
    expect(catalog).toHaveLength(10)
    expect(catalog.every((s) => s.reason.kind === 'catalog' && s.movie.poster)).toBe(true)
  })
})
