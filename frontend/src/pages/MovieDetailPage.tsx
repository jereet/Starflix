import type React from 'react'
import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import {
  ArrowLeft,
  Calendar,
  Clapperboard,
  Clock,
  Film,
  Languages,
  MessageSquare,
  Sparkles,
  Star,
  Users,
} from 'lucide-react'
import {
  DEFAULT_REVIEWS_PAGE_SIZE,
  fetchMovieById,
  fetchMovieReviews,
} from '../api/catalog'
import { fetchSimilarMovies } from '../api/recommendations'
import { ApiRequestError, isLockedError } from '../api/client'
import { useNotifications } from '../context/notificationsContext'
import { useToast } from '../context/toastContext'
import {
  ORIGINAL_SELECTION,
  TRANSLATION_OPTIONS,
  type TranslationSelection,
} from '../constants/languages'
import { useTranslatedTexts } from '../hooks/useTranslatedTexts'
import { translationErrorMessage } from '../utils/translationErrors'
import { TranslatableText } from '../components/movies/TranslatableText'
import { TranslationNotice } from '../components/movies/TranslationNotice'
import { Select } from '../components/ui/Select'
import { useReportLocked } from '../hooks/useReportLocked'
import { getGenreLabel } from '../constants/genres'
import { MovieRail } from '../components/movies/MovieRail'
import { MovieReviewsSection } from '../components/movies/MovieReviewsSection'
import { ReviewForm } from '../components/movies/ReviewForm'
import { EmptyState } from '../components/ui/EmptyState'
import { ErrorState } from '../components/ui/ErrorState'
import { InfoCard, type InfoCardRow } from '../components/ui/InfoCard'
import { MovieDetailSkeleton } from '../components/ui/Skeleton'

function parseReviewsPage(raw: string | null): number {
  if (!raw) return 1
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1
}

function formatReleaseDate(isoDate: string): string {
  const parsed = new Date(isoDate)
  if (Number.isNaN(parsed.getTime())) return isoDate
  return new Intl.DateTimeFormat('es-AR', {
    day: '2-digit',
    month: 'long',
    year: 'numeric',
  }).format(parsed)
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('es-AR').format(value)
}

interface MovieDetailLocationState {
  movieId?: string
}

export const MovieDetailPage: React.FC = () => {
  const { slug = '' } = useParams<{ slug: string }>()
  const location = useLocation()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [failedPosterUrl, setFailedPosterUrl] = useState<string | null>(null)
  const { isBlocked } = useNotifications()
  const { showToast } = useToast()
  // Idioma de traducción de sinopsis y reseñas; dura lo que la página (no se persiste).
  const [translationLanguage, setTranslationLanguage] =
    useState<TranslationSelection>(ORIGINAL_SELECTION)
  const recommendationsBlocked = isBlocked('recommendations')

  const stateMovieId = (location.state as MovieDetailLocationState | null)?.movieId
  const reviewsPage = parseReviewsPage(searchParams.get('reviewsPage'))

  const movieQuery = useQuery({
    queryKey: ['movie', slug, stateMovieId ?? null],
    queryFn: ({ signal }) => fetchMovieById(slug, signal, stateMovieId),
    enabled: Boolean(slug),
  })

  const movie = movieQuery.data
  const movieId = movie?.id ?? ''

  // Scroll directly to hash section (e.g. #reviews) once the movie detail renders, or to top on fresh navigation
  useEffect(() => {
    if (!movieId) return

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches

    if (location.hash) {
      const targetId = location.hash.slice(1)
      const targetElement = document.getElementById(targetId)
      if (targetElement && typeof targetElement.scrollIntoView === 'function') {
        targetElement.scrollIntoView({
          behavior: prefersReducedMotion ? 'auto' : 'smooth',
          block: 'start',
        })
      }
      return
    }

    if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      window.scrollTo({ top: 0, behavior: 'auto' })
    }
  }, [movieId, location.hash])

  const reviewsQuery = useQuery({
    queryKey: [
      'movie-reviews',
      movieId,
      { page: reviewsPage, limit: DEFAULT_REVIEWS_PAGE_SIZE },
    ],
    queryFn: ({ signal }) =>
      fetchMovieReviews(
        movieId,
        { page: reviewsPage, limit: DEFAULT_REVIEWS_PAGE_SIZE },
        signal,
      ),
    enabled: Boolean(movieId),
    placeholderData: keepPreviousData,
  })

  const similarQuery = useQuery({
    queryKey: ['movie-similar', movieId],
    queryFn: ({ signal }) => fetchSimilarMovies(movieId, signal),
    enabled: Boolean(movieId) && !recommendationsBlocked,
  })

  // Un 423 oculta "Películas similares" hasta recargar; el reintento silencioso solo dispara el aviso.
  useReportLocked('recommendations', similarQuery.error, (signal) =>
    fetchSimilarMovies(movieId, signal),
  )
  const hideSimilar = recommendationsBlocked || isLockedError(similarQuery.error)

  // Sinopsis visible: corta y, si difiere, la extendida (o solo la extendida si no hay corta).
  const shortPlot = movie?.plot?.trim() || null
  const extendedPlot = movie?.fullplot?.trim() || null
  const displayedExtendedPlot = extendedPlot && extendedPlot !== shortPlot ? extendedPlot : null

  // Ante cualquier error de traducción: un único toast (id fijo, aunque fallen sinopsis y
  // reseñas) y el desplegable vuelve a "Original", con los textos originales.
  const handleTranslationError = (error: unknown) => {
    showToast({
      id: 'translation-error',
      variant: 'error',
      message: translationErrorMessage(error),
    })
    setTranslationLanguage(ORIGINAL_SELECTION)
  }

  const synopsisTranslation = useTranslatedTexts(
    [shortPlot, displayedExtendedPlot],
    translationLanguage,
    { contentType: 'synopsis', movieTitle: movie?.title, onError: handleTranslationError },
  )
  const reviewsTranslation = useTranslatedTexts(
    (reviewsQuery.data?.items ?? []).map((review) => review.comment),
    translationLanguage,
    { contentType: 'review', onError: handleTranslationError },
  )

  const activeTranslationLanguage =
    translationLanguage === ORIGINAL_SELECTION ? null : translationLanguage
  const showOriginal = () => setTranslationLanguage(ORIGINAL_SELECTION)

  const infoRows = useMemo<InfoCardRow[]>(() => {
    if (!movie) return []
    const rows: InfoCardRow[] = []

    if (movie.year !== null) {
      rows.push({ label: 'Año', value: String(movie.year) })
    }
    if (movie.runtime !== null) {
      rows.push({ label: 'Duración', value: `${movie.runtime} min` })
    }
    if (movie.released) {
      rows.push({ label: 'Estreno', value: formatReleaseDate(movie.released) })
    }
    if (movie.rated) {
      rows.push({ label: 'Clasificación', value: movie.rated })
    }
    if (movie.genres.length > 0) {
      rows.push({
        label: 'Géneros',
        value: movie.genres.map(getGenreLabel).join(', '),
      })
    }
    if (movie.directors.length > 0) {
      rows.push({ label: 'Dirección', value: movie.directors.join(', ') })
    }
    if (movie.imdb?.rating !== null && movie.imdb?.rating !== undefined) {
      rows.push({
        label: 'IMDb',
        value: `${movie.imdb.rating.toFixed(1)} / 10`,
      })
    }
    if (movie.imdb?.votes !== null && movie.imdb?.votes !== undefined) {
      rows.push({
        label: 'Votos IMDb',
        value: formatNumber(movie.imdb.votes),
      })
    }

    return rows
  }, [movie])

  const handleReviewsPageChange = (nextPage: number) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (nextPage <= 1) {
        next.delete('reviewsPage')
      } else {
        next.set('reviewsPage', String(nextPage))
      }
      return next
    })
  }

  if (movieQuery.isPending) {
    return <MovieDetailSkeleton />
  }

  const isNotFound =
    !slug ||
    (movieQuery.isError &&
      movieQuery.error instanceof ApiRequestError &&
      movieQuery.error.status === 404)

  if (isNotFound) {
    return (
      <div className="starflix-container py-12 md:py-16 flex-1 flex flex-col justify-center">
        <div className="max-w-xl mx-auto w-full">
          <EmptyState
            icon={<Film className="w-10 h-10 stroke-[1.5]" />}
            title="Película no encontrada"
            description="No encontramos ninguna ficha en el catálogo con ese identificador. Puede haber sido removida o el enlace es incorrecto."
            actionLabel="Volver al catálogo"
            onAction={() => navigate('/movies')}
          />
        </div>
      </div>
    )
  }

  if (movieQuery.isError || !movie) {
    return (
      <div className="starflix-container py-12 md:py-16 flex-1 flex flex-col justify-center">
        <div className="max-w-xl mx-auto w-full">
          <ErrorState
            title="No pudimos cargar la ficha"
            message={
              movieQuery.error instanceof Error
                ? movieQuery.error.message
                : 'Ocurrió un error al consultar los detalles de la película.'
            }
            onRetry={() => {
              void movieQuery.refetch()
            }}
          />
        </div>
      </div>
    )
  }

  const hasValidPoster = Boolean(movie.poster && failedPosterUrl !== movie.poster)
  const [translatedShortPlot, translatedExtendedPlot] = synopsisTranslation.translated ?? [
    null,
    null,
  ]
  const rating = movie.imdb?.rating ?? null

  return (
    <div className="flex-1 flex flex-col min-w-0">
      {/* Backdrop & Header */}
      <section
        aria-label={`Cabecera de ${movie.title}`}
        className="relative w-full min-h-[360px] md:min-h-[460px] flex flex-col justify-between overflow-hidden border-b border-starflix-muted/30 bg-starflix-bg"
      >
        {hasValidPoster && movie.poster && (
          <img
            src={movie.poster}
            alt=""
            aria-hidden="true"
            loading="eager"
            decoding="async"
            onError={() => setFailedPosterUrl(movie.poster)}
            className="absolute inset-0 w-full h-full object-cover opacity-25 blur-sm scale-105 pointer-events-none motion-reduce:scale-100"
          />
        )}

        {/* Scrim + radial brand glow */}
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(115,46,225,0.25),transparent_70%)] pointer-events-none"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-starflix-bg via-starflix-bg/75 to-starflix-bg/40 pointer-events-none"
        />

        <div className="starflix-container relative z-10 flex-1 flex flex-col justify-between gap-8 py-6 md:py-10">
          <Link
            to="/movies"
            className="inline-flex items-center gap-2 min-h-11 text-sm font-semibold text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded px-2 -ml-2 w-fit"
          >
            <ArrowLeft className="w-4 h-4" aria-hidden="true" />
            <span>Volver a películas</span>
          </Link>

          <div className="flex flex-col md:flex-row gap-6 md:gap-10 items-start md:items-end">
            {/* Poster 2:3 */}
            <div className="w-36 sm:w-44 md:w-52 aspect-[2/3] rounded-xl overflow-hidden bg-starflix-surface border border-starflix-muted/30 shadow-lg shrink-0 relative">
              {hasValidPoster && movie.poster ? (
                <img
                  src={movie.poster}
                  alt={`Póster de ${movie.title}`}
                  loading="eager"
                  decoding="async"
                  width={400}
                  height={600}
                  onError={() => setFailedPosterUrl(movie.poster)}
                  className="w-full h-full object-cover"
                />
              ) : (
                <div
                  role="img"
                  aria-label={`Sin póster disponible para ${movie.title}`}
                  className="w-full h-full flex flex-col items-center justify-center gap-3 p-4 text-center bg-starflix-surface"
                >
                  <Film
                    className="w-10 h-10 text-starflix-muted stroke-[1.25]"
                    aria-hidden="true"
                  />
                  <span className="text-xs font-semibold uppercase tracking-wide text-starflix-text-secondary line-clamp-3">
                    {movie.title}
                  </span>
                </div>
              )}
            </div>

            {/* Title, metadata & CTAs */}
            <div className="flex-1 min-w-0 space-y-4 max-w-2xl">
              <p className="font-eyebrow text-starflix-accent">FICHA DEL CATÁLOGO</p>

              <h1 className="font-page-title text-starflix-text break-words">{movie.title}</h1>

              {/* Metadata row */}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2 font-metadata text-xs sm:text-sm text-starflix-text-secondary">
                {movie.year !== null && (
                  <span className="inline-flex items-center gap-1.5">
                    <Calendar className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{movie.year}</span>
                  </span>
                )}
                {movie.runtime !== null && (
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{movie.runtime} min</span>
                  </span>
                )}
                {movie.rated && (
                  <span className="px-2 py-0.5 rounded bg-starflix-muted/30 border border-starflix-muted/40 text-starflix-text text-xs font-semibold">
                    {movie.rated}
                  </span>
                )}
                {rating !== null && (
                  <span
                    className="inline-flex items-center gap-1 text-starflix-accent font-semibold tabular-nums"
                    aria-label={`Calificación IMDb ${rating.toFixed(1)}`}
                  >
                    <Star className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                    <span>{rating.toFixed(1)}</span>
                  </span>
                )}
              </div>

              {/* Genre links */}
              {movie.genres.length > 0 && (
                <div className="flex flex-wrap gap-2" aria-label="Géneros de la película">
                  {movie.genres.map((genre) => (
                    <Link
                      key={genre}
                      to={`/movies?genre=${encodeURIComponent(genre)}`}
                      className="h-9 px-3.5 rounded-full inline-flex items-center text-xs font-semibold bg-starflix-surface border border-starflix-border text-starflix-text-secondary hover:border-starflix-accent hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
                    >
                      {getGenreLabel(genre)}
                    </Link>
                  ))}
                </div>
              )}

              {/* Action buttons per D11.6 */}
              <div className="flex flex-wrap items-center gap-4 pt-2">
                <a
                  href="#reviews"
                  className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
                >
                  <MessageSquare className="w-4 h-4" aria-hidden="true" />
                  <span>Escribir reseña</span>
                </a>
                <a
                  href="#similar"
                  className="h-12 px-6 rounded-md bg-starflix-text text-starflix-bg font-semibold inline-flex items-center gap-2 hover:bg-starflix-text/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
                >
                  <Sparkles className="w-4 h-4" aria-hidden="true" />
                  <span>Ver similares</span>
                </a>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Main Content + Sidebar */}
      <div className="starflix-container py-10 md:py-12 grid grid-cols-1 md:grid-cols-3 gap-10">
        <div className="md:col-span-2 space-y-10 min-w-0">
          {/* Synopsis */}
          <section aria-labelledby="synopsis-heading" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
              <h2 id="synopsis-heading" className="font-section-title text-starflix-text">
                Sinopsis
              </h2>
              <Select
                label="Idioma"
                icon={<Languages className="w-3.5 h-3.5 text-starflix-accent" aria-hidden="true" />}
                value={translationLanguage}
                options={TRANSLATION_OPTIONS}
                onChange={setTranslationLanguage}
              />
            </div>

            {activeTranslationLanguage && (shortPlot || displayedExtendedPlot) && (
              <TranslationNotice
                language={activeTranslationLanguage}
                isTranslating={synopsisTranslation.isTranslating}
                subject="Sinopsis traducida"
                onShowOriginal={showOriginal}
              />
            )}

            {shortPlot ? (
              <TranslatableText
                original={shortPlot}
                translated={translatedShortPlot}
                isTranslating={synopsisTranslation.isTranslating}
                language={translationLanguage}
                className="font-body text-starflix-text/80 max-w-3xl"
              />
            ) : !extendedPlot ? (
              <p className="font-body text-starflix-text-secondary">
                No hay sinopsis disponible para esta película.
              </p>
            ) : null}

            {displayedExtendedPlot && (
              <div className={shortPlot ? 'pt-2 space-y-2' : ''}>
                {shortPlot && (
                  <h3 className="font-card-title text-sm uppercase tracking-wide text-starflix-text-secondary">
                    Sinopsis extendida
                  </h3>
                )}
                <TranslatableText
                  original={displayedExtendedPlot}
                  translated={translatedExtendedPlot}
                  isTranslating={synopsisTranslation.isTranslating}
                  language={translationLanguage}
                  className="font-body text-starflix-text/80 max-w-3xl"
                />
              </div>
            )}
          </section>

          {/* Credits: Director & Cast */}
          {(movie.directors.length > 0 || movie.cast.length > 0) && (
            <section
              aria-labelledby="credits-heading"
              className="pt-8 border-t border-starflix-muted/30 space-y-6"
            >
              <h2 id="credits-heading" className="font-section-title text-starflix-text">
                Equipo creativo y reparto
              </h2>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
                {movie.directors.length > 0 && (
                  <div className="p-5 rounded-xl bg-starflix-surface border border-starflix-border space-y-3">
                    <h3 className="font-card-title text-sm uppercase tracking-wide text-starflix-text flex items-center gap-2">
                      <Clapperboard
                        className="w-4 h-4 text-starflix-accent shrink-0"
                        aria-hidden="true"
                      />
                      <span>Dirección</span>
                    </h3>
                    <ul className="space-y-1.5 text-sm text-starflix-text/80">
                      {movie.directors.map((director) => (
                        <li key={director}>{director}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {movie.cast.length > 0 && (
                  <div className="p-5 rounded-xl bg-starflix-surface border border-starflix-border space-y-3">
                    <h3 className="font-card-title text-sm uppercase tracking-wide text-starflix-text flex items-center gap-2">
                      <Users
                        className="w-4 h-4 text-starflix-accent shrink-0"
                        aria-hidden="true"
                      />
                      <span>Reparto principal</span>
                    </h3>
                    <ul className="flex flex-wrap gap-2">
                      {movie.cast.map((actor) => (
                        <li
                          key={actor}
                          className="px-3 py-1 rounded-full text-xs font-medium bg-starflix-bg border border-starflix-border text-starflix-text"
                        >
                          {actor}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            </section>
          )}
        </div>

        {/* Technical Info Sidebar */}
        <InfoCard title="Ficha técnica" rows={infoRows} />
      </div>

      {/* Similar Movies Rail (above reviews) */}
      {!hideSimilar && (
        <div className="starflix-container pb-10">
          <MovieRail
            id="similar"
            title="Películas similares"
            movies={similarQuery.data?.items ?? []}
            isPending={similarQuery.isPending}
            isError={similarQuery.isError}
            error={similarQuery.error}
            onRetry={() => {
              void similarQuery.refetch()
            }}
            emptyTitle="No encontramos películas similares"
            emptyDescription="Todavía no hay suficientes datos de similitud para esta película."
            className="pt-8 border-t border-starflix-muted/30"
          />
        </div>
      )}

      {/* Review Form & Community Reviews */}
      <div className="starflix-container pb-12 md:pb-16">
        <div
          id="reviews"
          className="pt-8 border-t border-starflix-muted/30 space-y-8 scroll-mt-24 max-w-4xl"
        >
          <ReviewForm movieId={movie.id} movieTitle={movie.title} />

          <MovieReviewsSection
            data={reviewsQuery.data}
            page={reviewsPage}
            isPending={reviewsQuery.isPending}
            isFetching={reviewsQuery.isFetching}
            isError={reviewsQuery.isError}
            errorMessage={
              reviewsQuery.error instanceof Error ? reviewsQuery.error.message : undefined
            }
            onPageChange={handleReviewsPageChange}
            onRetry={() => {
              void reviewsQuery.refetch()
            }}
            translation={{
              language: translationLanguage,
              comments: reviewsTranslation.translated,
              isTranslating: reviewsTranslation.isTranslating,
              notice:
                activeTranslationLanguage &&
                (reviewsQuery.data?.items ?? []).some((review) => review.comment.trim()) ? (
                  <TranslationNotice
                    language={activeTranslationLanguage}
                    isTranslating={reviewsTranslation.isTranslating}
                    subject="Reseñas traducidas"
                    onShowOriginal={showOriginal}
                  />
                ) : undefined,
            }}
          />
        </div>
      </div>
    </div>
  )
}
