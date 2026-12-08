import type React from 'react'
import { useMemo } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { fetchMovies } from '../api/catalog'
import { fetchRecommendations } from '../api/recommendations'
import { isLockedError } from '../api/client'
import { useNotifications } from '../context/notificationsContext'
import { useReportLocked } from '../hooks/useReportLocked'
import { useActiveUser } from '../context/userContext'
import { HeroCarousel } from '../components/home/HeroCarousel'
import { MovieRail } from '../components/movies/MovieRail'
import { GenreTile } from '../components/ui/GenreTile'

const FEATURED_HERO_LIMIT = 5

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

export const HomePage: React.FC = () => {
  const { activeUser, openUserMenu } = useActiveUser()
  const { isBlocked } = useNotifications()
  const recommendationsBlocked = isBlocked('recommendations')
  const activeUserId = activeUser?.id ?? null

  const featuredQuery = useQuery({
    queryKey: ['movies', 'featured', FEATURED_HERO_LIMIT],
    queryFn: ({ signal }) => fetchMovies({ page: 1, limit: FEATURED_HERO_LIMIT }, signal),
  })

  const recommendationsQuery = useQuery({
    queryKey: ['recommendations', activeUserId ?? 'popular'],
    queryFn: ({ signal }) => fetchRecommendations(activeUserId, signal),
    enabled: !recommendationsBlocked,
  })

  // Un 423 oculta el riel hasta recargar; el reintento silencioso solo dispara el aviso.
  useReportLocked('recommendations', recommendationsQuery.error, (signal) =>
    fetchRecommendations(activeUserId, signal),
  )
  const hideRecommendations =
    recommendationsBlocked || isLockedError(recommendationsQuery.error)

  const featuredMovies = useMemo(() => {
    const items = featuredQuery.data?.items ?? []
    return [...items].sort((a, b) => (b.imdb?.rating ?? 0) - (a.imdb?.rating ?? 0))
  }, [featuredQuery.data?.items])

  const heroEyebrow = activeUser ? 'RECOMENDADO PARA VOS' : 'TU PRÓXIMA OBSESIÓN'

  return (
    <div className="flex-1 flex flex-col min-w-0">
      {/* Featured Movies Hero Carousel */}
      <HeroCarousel
        movies={featuredMovies}
        eyebrow={heroEyebrow}
        isPending={featuredQuery.isPending}
        isError={featuredQuery.isError}
        errorMessage={
          featuredQuery.error instanceof Error ? featuredQuery.error.message : undefined
        }
        onRetry={() => {
          void featuredQuery.refetch()
        }}
      />

      {/* Personalized / Popular Recommendations Rail per D11.6 */}
      {!hideRecommendations && (
        <MovieRail
          title="Recomendadas para vos"
          headerAction={
            !activeUser ? (
              <button
                type="button"
                onClick={openUserMenu}
                className="text-sm font-semibold text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded px-2 py-1 cursor-pointer"
              >
                Elegir usuario para personalizar
              </button>
            ) : undefined
          }
          movies={recommendationsQuery.data?.items ?? []}
          isPending={recommendationsQuery.isPending}
          isError={recommendationsQuery.isError}
          error={recommendationsQuery.error}
          onRetry={() => {
            void recommendationsQuery.refetch()
          }}
          hideWhenEmpty
          className="starflix-container pt-12 md:pt-16"
        />
      )}

      {/* Mood Tiles Section per D11.6 */}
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
