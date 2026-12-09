import type { Movie } from '../types/catalog'

/** Cantidad fija de slides del carrusel principal de la home. */
export const HERO_SLIDE_COUNT = 10

/** Populares pedidas para sortear el carrusel (el servicio admite hasta 50). */
export const HERO_POPULAR_POOL = 30

/**
 * Reparto del carrusel con usuario activo: 4 personalizadas, 3 "Porque te gustó…" y
 * 3 aclamadas. Si una fuente no alcanza, se completa con las otras en ese mismo orden.
 */
export const HERO_MIX = { personalized: 4, because: 3, acclaimed: 3 } as const

export type HeroSlideReason =
  | { kind: 'personalized' }
  | { kind: 'because'; sourceTitle: string }
  | { kind: 'acclaimed' }
  | { kind: 'catalog' }

export interface HeroSlide {
  movie: Movie
  reason: HeroSlideReason
}

/** Película similar a una que el usuario calificó positivamente. */
export interface BecauseYouLikedSource {
  sourceTitle: string
  movies: Movie[]
}

/** Etiqueta visible del motivo del slide (`null` = etiqueta neutra). */
export function heroSlideLabel(reason: HeroSlideReason): string | null {
  switch (reason.kind) {
    case 'personalized':
      return 'Recomendada para vos'
    case 'because':
      return `Porque te gustó ${reason.sourceTitle}`
    case 'acclaimed':
      return 'Aclamada por Starflix'
    case 'catalog':
      return null
  }
}

/** PRNG determinístico (mulberry32): misma semilla, mismo orden durante la vida de la página. */
export function createSeededRandom(seed: number): () => number {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = state
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Elige `count` elementos al azar sin repetir (Fisher-Yates parcial sobre una copia). */
export function pickRandom<T>(items: readonly T[], count: number, random: () => number): T[] {
  const pool = [...items]
  const limit = Math.min(count, pool.length)
  for (let i = 0; i < limit; i += 1) {
    const j = i + Math.floor(random() * (pool.length - i))
    ;[pool[i], pool[j]] = [pool[j], pool[i]]
  }
  return pool.slice(0, limit)
}

function uniqueById(movies: readonly Movie[]): Movie[] {
  const seen = new Set<string>()
  return movies.filter((movie) => {
    if (seen.has(movie.id)) return false
    seen.add(movie.id)
    return true
  })
}

/** Carrusel sin usuario activo: 10 populares al azar, etiquetadas como aclamadas. */
export function buildAcclaimedHero(popular: readonly Movie[], random: () => number): HeroSlide[] {
  return pickRandom(uniqueById(popular), HERO_SLIDE_COUNT, random).map((movie) => ({
    movie,
    reason: { kind: 'acclaimed' },
  }))
}

/**
 * Fallback mientras recomendaciones responde `423`: películas del catálogo al azar, con
 * etiqueta neutra. Prefiere títulos con póster si alcanzan para completar el carrusel.
 */
export function buildCatalogHero(catalog: readonly Movie[], random: () => number): HeroSlide[] {
  const unique = uniqueById(catalog)
  const withPoster = unique.filter((movie) => Boolean(movie.poster))
  const pool = withPoster.length >= HERO_SLIDE_COUNT ? withPoster : unique
  return pickRandom(pool, HERO_SLIDE_COUNT, random).map((movie) => ({
    movie,
    reason: { kind: 'catalog' },
  }))
}

/**
 * Carrusel con usuario activo. Toma cupos de cada fuente sin duplicados (prioridad:
 * personalizadas, "Porque te gustó…", aclamadas), completa los faltantes con las otras
 * fuentes y luego intercala las tres listas (P, B, A, P, B, A…).
 */
export function buildPersonalizedHero(input: {
  personalized: readonly Movie[]
  because: readonly BecauseYouLikedSource[]
  acclaimed: readonly Movie[]
}): HeroSlide[] {
  const used = new Set<string>()

  const personalizedPool: HeroSlide[] = input.personalized.map((movie) => ({
    movie,
    reason: { kind: 'personalized' },
  }))

  // Round-robin entre las películas que gustaron para repartir la variedad.
  const becausePool: HeroSlide[] = []
  const longest = Math.max(0, ...input.because.map((source) => source.movies.length))
  for (let i = 0; i < longest; i += 1) {
    for (const source of input.because) {
      const movie = source.movies[i]
      if (movie) becausePool.push({ movie, reason: { kind: 'because', sourceTitle: source.sourceTitle } })
    }
  }

  const acclaimedPool: HeroSlide[] = input.acclaimed.map((movie) => ({
    movie,
    reason: { kind: 'acclaimed' },
  }))

  const pools = [personalizedPool, becausePool, acclaimedPool]
  const picked: HeroSlide[][] = [[], [], []]
  const cursors = [0, 0, 0]

  const takeFrom = (index: number, count: number) => {
    const pool = pools[index]
    while (count > 0 && cursors[index] < pool.length) {
      const slide = pool[cursors[index]]
      cursors[index] += 1
      if (used.has(slide.movie.id)) continue
      used.add(slide.movie.id)
      picked[index].push(slide)
      count -= 1
    }
  }

  takeFrom(0, HERO_MIX.personalized)
  takeFrom(1, HERO_MIX.because)
  takeFrom(2, HERO_MIX.acclaimed)

  const total = () => picked.reduce((sum, list) => sum + list.length, 0)
  for (let index = 0; index < pools.length && total() < HERO_SLIDE_COUNT; index += 1) {
    takeFrom(index, HERO_SLIDE_COUNT - total())
  }

  const slides: HeroSlide[] = []
  const longestPicked = Math.max(...picked.map((list) => list.length))
  for (let i = 0; i < longestPicked; i += 1) {
    for (const list of picked) {
      if (list[i]) slides.push(list[i])
    }
  }
  return slides.slice(0, HERO_SLIDE_COUNT)
}
