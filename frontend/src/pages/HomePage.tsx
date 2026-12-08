import type React from 'react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQueries, useQuery, type UseQueryResult } from '@tanstack/react-query'
import { fetchMovies } from '../api/catalog'
import { fetchRecommendations, fetchSimilarMovies } from '../api/recommendations'
import { fetchUserReviews } from '../api/users'
import { isLockedError } from '../api/client'
import { useNotifications } from '../context/notificationsContext'
import { useReportLocked } from '../hooks/useReportLocked'
import { useActiveUser } from '../context/userContext'
import { HeroCarousel } from '../components/home/HeroCarousel'
import { MovieRail } from '../components/movies/MovieRail'
import { GenreTile } from '../components/ui/GenreTile'
import type { Movie } from '../types/catalog'
import {
  HERO_POPULAR_POOL,
  buildAcclaimedHero,
  buildCatalogHero,
  buildPersonalizedHero,
  createSeededRandom,
  pickRandom,
  type HeroSlide,
} from '../utils/homeCarousel'

/** Reseña positiva: calificación de 4 o 5 estrellas. */
const POSITIVE_MIN_RATING = 4
/** Máximo de rieles "Porque te gustó…". */
const MAX_BECAUSE_RAILS = 3
/** Reseñas pedidas para cubrir posibles duplicados del dataset sin curar. */
const POSITIVE_REVIEWS_LIMIT = 10
/** Títulos visibles del riel "Aclamadas por Starflix". */
const ACCLAIMED_RAIL_SIZE = 12
/** Página del catálogo usada como fallback del carrusel mientras recomendaciones da `423`. */
const FALLBACK_PAGE_SIZE = 30

const MOOD_GENRES = [
  { name: 'Acción & Aventura', genres: ['Action', 'Adventure'], description: 'Adrenalina pura' },
  {
    name: 'Ciencia Ficción',
    genres: ['Sci-Fi'],
    description: 'Futuros y realidades alternas',
  },
  { name: 'Drama & Suspenso', genres: ['Drama', 'Thriller'], description: 'Narrativas intensas' },
  { name: 'Comedia', genres: ['Comedy'], description: 'Risas aseguradas' },
] as const

/** Una consulta deshabilitada (fetchStatus `idle`) cuenta como resuelta. */
function isSettled(query: Pick<UseQueryResult, 'isPending' | 'fetchStatus'>): boolean {
  return !query.isPending || query.fetchStatus === 'idle'
}

/** Catálogo al azar: lee la primera página para conocer el total y luego una página aleatoria. */
async function fetchRandomCatalogPage(random: () => number, signal?: AbortSignal): Promise<Movie[]> {
  const first = await fetchMovies({ page: 1, limit: FALLBACK_PAGE_SIZE }, signal)
  if (first.totalPages <= 1) return first.items
  const page = 1 + Math.floor(random() * first.totalPages)
  if (page === 1) return first.items
  const chosen = await fetchMovies({ page, limit: FALLBACK_PAGE_SIZE }, signal)
  return chosen.items.length > 0 ? chosen.items : first.items
}

export const HomePage: React.FC = () => {
  const { activeUser } = useActiveUser()
  const { isBlocked } = useNotifications()
  const recommendationsBlocked = isBlocked('recommendations')
  const activeUserId = activeUser?.id ?? null
  const isLoggedIn = activeUserId !== null

  // Semilla por carga de página: el orden aleatorio no cambia con re-renders ni refetch.
  const [seed] = useState(() => Math.floor(Math.random() * 2 ** 32))

  const popularQuery = useQuery({
    queryKey: ['recommendations', 'popular', HERO_POPULAR_POOL],
    queryFn: ({ signal }) => fetchRecommendations(null, signal, { limit: HERO_POPULAR_POOL }),
    enabled: !recommendationsBlocked,
  })

  const personalQuery = useQuery({
    queryKey: ['recommendations', activeUserId],
    queryFn: ({ signal }) => fetchRecommendations(activeUserId, signal),
    enabled: isLoggedIn && !recommendationsBlocked,
  })

  const positiveReviewsQuery = useQuery({
    queryKey: ['user-reviews', activeUserId, POSITIVE_MIN_RATING, POSITIVE_REVIEWS_LIMIT],
    queryFn: ({ signal }) =>
      fetchUserReviews(
        activeUserId as string,
        { minRating: POSITIVE_MIN_RATING, limit: POSITIVE_REVIEWS_LIMIT },
        signal,
      ),
    enabled: isLoggedIn && !recommendationsBlocked,
  })

  // Hasta tres películas distintas, ya ordenadas por 5★ primero y luego más recientes.
  const likedMovies = useMemo(() => {
    if (!isLoggedIn) return []
    const seen = new Set<string>()
    const liked: { movieId: string; title: string }[] = []
    for (const review of positiveReviewsQuery.data?.items ?? []) {
      if (seen.has(review.movieId)) continue
      seen.add(review.movieId)
      liked.push({ movieId: review.movieId, title: review.movieTitle })
      if (liked.length === MAX_BECAUSE_RAILS) break
    }
    return liked
  }, [isLoggedIn, positiveReviewsQuery.data?.items])

  const similarQueries = useQueries({
    queries: likedMovies.map((liked) => ({
      queryKey: ['movie-similar', liked.movieId],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchSimilarMovies(liked.movieId, signal),
      enabled: !recommendationsBlocked,
    })),
  })

  // Un 423 de cualquier endpoint de recomendaciones oculta sus secciones hasta recargar;
  // el reintento silencioso (populares) solo dispara el aviso.
  const lockedError = [popularQuery, personalQuery, ...similarQueries]
    .map((query) => query.error)
    .find(isLockedError)
  useReportLocked('recommendations', lockedError ?? null, (signal) =>
    fetchRecommendations(null, signal),
  )
  const hideRecommendations = recommendationsBlocked || lockedError !== undefined

  // Sin populares (423 o error) el carrusel usa el catálogo: nunca queda vacío.
  const heroFromCatalog =
    !popularQuery.data && (hideRecommendations || popularQuery.isError)

  const fallbackQuery = useQuery({
    queryKey: ['movies', 'home-fallback', seed],
    queryFn: ({ signal }) => fetchRandomCatalogPage(createSeededRandom(seed), signal),
    enabled: heroFromCatalog,
    staleTime: Infinity,
  })

  const shuffledPopular = useMemo(
    () => pickRandom(popularQuery.data?.items ?? [], HERO_POPULAR_POOL, createSeededRandom(seed)),
    [popularQuery.data?.items, seed],
  )

  const personalizedSourcesSettled =
    !isLoggedIn ||
    (isSettled(personalQuery) &&
      isSettled(positiveReviewsQuery) &&
      similarQueries.every((query) => isSettled(query)))

  const heroSlides = useMemo<HeroSlide[]>(() => {
    if (heroFromCatalog) {
      return buildCatalogHero(fallbackQuery.data ?? [], createSeededRandom(seed + 1))
    }
    if (!popularQuery.data) return []
    if (!isLoggedIn) {
      return buildAcclaimedHero(popularQuery.data.items, createSeededRandom(seed))
    }
    return buildPersonalizedHero({
      personalized: personalQuery.data?.items ?? [],
      because: likedMovies.map((liked, index) => ({
        sourceTitle: liked.title,
        movies: similarQueries[index]?.data?.items ?? [],
      })),
      acclaimed: shuffledPopular,
    })
  }, [
    heroFromCatalog,
    fallbackQuery.data,
    popularQuery.data,
    isLoggedIn,
    personalQuery.data?.items,
    likedMovies,
    similarQueries,
    shuffledPopular,
    seed,
  ])

  const heroQuery = heroFromCatalog ? fallbackQuery : popularQuery
  const heroPending = heroFromCatalog
    ? fallbackQuery.isPending
    : popularQuery.isPending || !personalizedSourcesSettled

  return (
    <div className="flex-1 flex flex-col min-w-0">
      <HeroCarousel
        slides={heroSlides}
        isPending={heroPending}
        isError={heroQuery.isError}
        errorMessage={heroQuery.error instanceof Error ? heroQuery.error.message : undefined}
        onRetry={() => {
          void heroQuery.refetch()
        }}
      />

      {isLoggedIn && !hideRecommendations && (
        <>
          <MovieRail
            title="Recomendados para vos"
            movies={personalQuery.data?.items ?? []}
            isPending={personalQuery.isPending}
            isError={personalQuery.isError}
            error={personalQuery.error}
            onRetry={() => {
              void personalQuery.refetch()
            }}
            hideWhenEmpty
            className="starflix-container pt-12 md:pt-16"
          />

          <MovieRail
            title="Aclamadas por Starflix"
            movies={(popularQuery.data?.items ?? []).slice(0, ACCLAIMED_RAIL_SIZE)}
            isPending={popularQuery.isPending}
            isError={popularQuery.isError}
            error={popularQuery.error}
            onRetry={() => {
              void popularQuery.refetch()
            }}
            hideWhenEmpty
            className="starflix-container pt-12 md:pt-16"
          />

          {likedMovies.map((liked, index) => {
            const query = similarQueries[index]
            return (
              <MovieRail
                key={liked.movieId}
                title={`Porque te gustó ${liked.title}`}
                movies={query?.data?.items ?? []}
                isPending={query?.isPending ?? true}
                isError={query?.isError ?? false}
                error={query?.error}
                onRetry={() => {
                  void query?.refetch()
                }}
                hideWhenEmpty
                className="starflix-container pt-12 md:pt-16"
              />
            )
          })}
        </>
      )}

      <section aria-labelledby="mood-heading" className="starflix-container py-12 md:py-16">
        <div className="mb-8 flex flex-col sm:flex-row sm:items-baseline justify-between gap-2">
          <h2 id="mood-heading" className="font-section-title text-starflix-text">
            Según tu estado de ánimo
          </h2>

          <Link
            to="/movies"
            className="text-sm font-semibold text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded w-fit"
          >
            Ver todo →
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          {MOOD_GENRES.map((genre) => (
            <GenreTile
              key={genre.name}
              name={genre.name}
              genres={genre.genres}
              description={genre.description}
            />
          ))}
        </div>
      </section>
    </div>
  )
}
