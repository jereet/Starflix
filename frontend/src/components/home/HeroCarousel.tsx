import type React from 'react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ChevronLeft,
  ChevronRight,
  Compass,
  Film,
  MessageSquare,
  RotateCcw,
  Sparkles,
  Star,
} from 'lucide-react'
import { getGenreLabel } from '../../constants/genres'
import { prefersReducedMotion } from '../../utils/motion'
import { getMoviePath } from '../../utils/slug'
import { HeroSkeleton } from '../ui/Skeleton'
import { heroSlideLabel, type HeroSlide } from '../../utils/homeCarousel'

export interface HeroCarouselProps {
  slides: HeroSlide[]
  /** Etiqueta de los slides sin motivo (fallback de catálogo). */
  neutralLabel?: string
  isPending: boolean
  isError: boolean
  errorMessage?: string
  onRetry: () => void
}

const AUTOPLAY_INTERVAL_MS = 15_000

export const HeroCarousel: React.FC<HeroCarouselProps> = ({
  slides,
  neutralLabel = 'Tu próxima obsesión',
  isPending,
  isError,
  errorMessage,
  onRetry,
}) => {
  const [slideState, setSlideState] = useState<{ index: number; direction: 'next' | 'prev' }>({
    index: 0,
    direction: 'next',
  })
  const [failedPosterUrls, setFailedPosterUrls] = useState<string[]>([])

  const markPosterFailed = (posterUrl: string | null) => {
    if (!posterUrl) return
    setFailedPosterUrls((prev) => (prev.includes(posterUrl) ? prev : [...prev, posterUrl]))
  }

  const activeIndex = slideState.index
  const movies = slides.map((slide) => slide.movie)
  // Con `prefers-reduced-motion: reduce` no hay avance automático: solo controles manuales.
  const [reducedMotion] = useState(prefersReducedMotion)
  const canAutoplay = !reducedMotion && !isPending && !isError && movies.length > 1

  useEffect(() => {
    if (!canAutoplay) return

    const timer = window.setTimeout(() => {
      setSlideState((prev) => ({
        index: (prev.index + 1) % movies.length,
        direction: 'next',
      }))
    }, AUTOPLAY_INTERVAL_MS)

    return () => window.clearTimeout(timer)
  }, [canAutoplay, activeIndex, movies.length])

  if (isPending) {
    return <HeroSkeleton />
  }

  if (isError) {
    return (
      <section
        aria-label="Destacadas del catálogo"
        className="relative w-full min-h-[min(60vh,520px)] flex items-center bg-starflix-bg border-b border-starflix-muted/20 overflow-hidden"
      >
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[radial-gradient(ellipse_80%_60%_at_50%_-20%,rgba(115,46,225,0.22),rgba(30,30,30,0))]"
        />
        <div className="starflix-container relative z-10 py-16 md:py-24">
          <div role="alert" className="max-w-[560px] flex flex-col gap-5">
            <span className="font-eyebrow px-3 py-1 rounded bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text inline-flex items-center gap-1.5 w-fit">
              <Sparkles className="w-3.5 h-3.5 text-starflix-accent" aria-hidden="true" />
              CATÁLOGO STARFLIX
            </span>
            <h1 className="font-page-title text-starflix-text">
              No pudimos cargar las películas destacadas
            </h1>
            <p className="font-body text-sm md:text-base text-starflix-text-secondary">
              {errorMessage ?? 'Ocurrió un problema al consultar el catálogo. Podés reintentar o explorar por género.'}
            </p>
            <div className="flex flex-wrap items-center gap-4 pt-2">
              <button
                type="button"
                onClick={onRetry}
                className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer"
              >
                <RotateCcw className="w-4 h-4" aria-hidden="true" />
                <span>Reintentar</span>
              </button>
              <Link
                to="/movies"
                className="h-12 px-6 rounded-md bg-starflix-text text-starflix-bg font-semibold inline-flex items-center gap-2 hover:bg-starflix-text/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
              >
                <Compass className="w-4 h-4" aria-hidden="true" />
                <span>Explorar catálogo</span>
              </Link>
            </div>
          </div>
        </div>
      </section>
    )
  }

  if (movies.length === 0) {
    return (
      <section
        aria-label="Bienvenida a Starflix"
        className="relative w-full min-h-[min(60vh,520px)] flex items-center bg-starflix-bg border-b border-starflix-muted/20 overflow-hidden"
      >
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-[radial-gradient(ellipse_80%_60%_at_50%_-20%,rgba(115,46,225,0.22),rgba(30,30,30,0))]"
        />
        <div className="starflix-container relative z-10 py-16 md:py-24">
          <div className="max-w-[560px] flex flex-col gap-6">
            <span className="font-eyebrow px-3 py-1 rounded bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text inline-flex items-center gap-1.5 w-fit">
              <Film className="w-3.5 h-3.5 text-starflix-accent" aria-hidden="true" />
              STARFLIX
            </span>
            <h1 className="font-display-title text-starflix-text">
              EXPLORÁ EL CATÁLOGO
            </h1>
            <p className="font-body text-sm md:text-base text-starflix-text/80">
              Todavía no hay películas destacadas disponibles. Ingresá al catálogo para buscar
              títulos o filtrar por género.
            </p>
            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to="/movies"
                className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
              >
                <Compass className="w-4 h-4" aria-hidden="true" />
                <span>Explorar catálogo</span>
              </Link>
            </div>
          </div>
        </div>
      </section>
    )
  }

  const safeIndex = activeIndex % movies.length
  const currentMovie = movies[safeIndex]
  const slideLabel = heroSlideLabel(slides[safeIndex].reason) ?? neutralLabel
  const hasMultiple = movies.length > 1
  const moviePath = getMoviePath(currentMovie)
  const hasValidPoster = Boolean(
    currentMovie.poster && !failedPosterUrls.includes(currentMovie.poster),
  )
  const rating = currentMovie.imdb?.rating ?? null
  const primaryGenreLabel = currentMovie.genres[0]
    ? getGenreLabel(currentMovie.genres[0])
    : null
  const genresSummary = currentMovie.genres.slice(0, 3).map(getGenreLabel).join(', ')
  const synopsis = currentMovie.plot?.trim() || currentMovie.fullplot?.trim() || null

  const goPrev = () => {
    setSlideState((prev) => ({
      index: (prev.index - 1 + movies.length) % movies.length,
      direction: 'prev',
    }))
  }

  const goNext = () => {
    setSlideState((prev) => ({
      index: (prev.index + 1) % movies.length,
      direction: 'next',
    }))
  }

  const goToSlide = (targetIndex: number) => {
    setSlideState((prev) => ({
      index: targetIndex,
      direction: targetIndex < prev.index ? 'prev' : 'next',
    }))
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLElement>) => {
    if (!hasMultiple) return
    if (event.key === 'ArrowLeft') {
      event.preventDefault()
      goPrev()
    } else if (event.key === 'ArrowRight') {
      event.preventDefault()
      goNext()
    }
  }

  return (
    <section
      aria-roledescription="carousel"
      aria-label="Películas destacadas"
      onKeyDown={handleKeyDown}
      className="relative w-full min-h-[calc(100svh-64px)] md:min-h-[calc(100svh-88px)] flex flex-col justify-between bg-starflix-bg overflow-hidden border-b border-starflix-muted/20"
    >
      {/* Ambient backdrop image */}
      {hasValidPoster && currentMovie.poster && (
        <img
          src={currentMovie.poster}
          alt=""
          aria-hidden="true"
          loading="eager"
          decoding="async"
          onError={() => markPosterFailed(currentMovie.poster)}
          className="absolute inset-0 w-full h-full object-cover object-center opacity-40 blur-sm scale-105 pointer-events-none motion-reduce:scale-100"
        />
      )}

      {/* Ambient glow & legibility scrim (darker behind left text, open over right poster) */}
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-[radial-gradient(ellipse_75%_65%_at_75%_35%,rgba(115,46,225,0.28),rgba(30,30,30,0))] pointer-events-none"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-gradient-to-t from-starflix-bg via-starflix-bg/45 to-starflix-bg/20 pointer-events-none"
      />
      <div
        aria-hidden="true"
        className="absolute inset-0 bg-gradient-to-r from-starflix-bg via-starflix-bg/80 to-starflix-bg/25 pointer-events-none"
      />

      {/* Slide Content */}
      <div className="starflix-container relative z-10 flex-1 flex items-center py-10 md:py-16">
        <div
          key={`${currentMovie.id}-${safeIndex}`}
          role="group"
          aria-roledescription="slide"
          aria-label={`${safeIndex + 1} de ${movies.length}: ${currentMovie.title}`}
          aria-live="off"
          aria-atomic="true"
          className={`w-full flex flex-col md:flex-row md:items-center md:justify-between gap-8 lg:gap-12 min-w-0 ${
            slideState.direction === 'prev' ? 'hero-slide-prev' : 'hero-slide-next'
          }`}
        >
          {/* Movie Info Column */}
          <div className="flex-1 min-w-0 max-w-2xl flex flex-col gap-5 md:gap-6">
            <div className="flex items-center gap-2 min-w-0">
              <p
                data-testid="hero-slide-label"
                title={slideLabel}
                className="font-eyebrow px-3 py-1 rounded bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text inline-flex items-center gap-1.5 max-w-full min-w-0"
              >
                <Sparkles className="w-3.5 h-3.5 shrink-0 text-starflix-accent" aria-hidden="true" />
                <span className="truncate">{slideLabel}</span>
              </p>
            </div>

            <h1 className="font-display-title text-starflix-text break-words">
              {currentMovie.title}
            </h1>

            {/* Real metadata row */}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 font-metadata text-xs md:text-sm text-starflix-text-secondary">
              {currentMovie.year !== null && (
                <span className="px-2 py-0.5 rounded bg-starflix-muted/30 border border-starflix-muted/40 text-starflix-text tabular-nums">
                  {currentMovie.year}
                </span>
              )}
              {currentMovie.rated && (
                <span className="px-2 py-0.5 rounded bg-starflix-surface border border-starflix-border text-starflix-text text-xs font-semibold">
                  {currentMovie.rated}
                </span>
              )}
              {currentMovie.runtime !== null && (
                <span className="inline-flex items-center gap-3 tabular-nums">
                  <span aria-hidden="true" className="hidden sm:inline">•</span>
                  <span>{currentMovie.runtime} min</span>
                </span>
              )}
              {genresSummary && (
                <span className="inline-flex items-center gap-3">
                  <span aria-hidden="true" className="hidden sm:inline">•</span>
                  <span>{genresSummary}</span>
                </span>
              )}
              {rating !== null && (
                <span className="inline-flex items-center gap-3">
                  <span aria-hidden="true" className="hidden sm:inline">•</span>
                  <span
                    className="inline-flex items-center gap-1 text-starflix-accent font-semibold tabular-nums"
                    aria-label={`Calificación IMDb ${rating.toFixed(1)}`}
                  >
                    <Star className="w-3 h-3 fill-current" aria-hidden="true" />
                    {rating.toFixed(1)}
                  </span>
                </span>
              )}
            </div>

            {synopsis && (
              <p className="font-body text-sm md:text-base text-starflix-text/85 line-clamp-3 max-w-2xl">
                {synopsis}
              </p>
            )}

            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to={moviePath}
                className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
              >
                <Film className="w-4 h-4" aria-hidden="true" />
                <span>Ver ficha</span>
              </Link>
              <Link
                to={`${moviePath}#reviews`}
                className="h-12 px-6 rounded-md bg-starflix-text text-starflix-bg font-semibold inline-flex items-center gap-2 hover:bg-starflix-text/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
              >
                <MessageSquare className="w-4 h-4" aria-hidden="true" />
                <span>Ver reseñas</span>
              </Link>
            </div>
          </div>

          {/* Crisp Foreground Poster Showcase (2:3) */}
          {hasValidPoster && currentMovie.poster && (
            <div className="relative shrink-0 self-start md:self-center">
              <div
                aria-hidden="true"
                className="absolute -inset-4 rounded-2xl bg-starflix-accent/20 blur-2xl opacity-75 pointer-events-none"
              />
              <Link
                to={moviePath}
                aria-label={`Póster de ${currentMovie.title}`}
                className="group relative block w-40 sm:w-48 md:w-56 lg:w-64 xl:w-72 aspect-[2/3] rounded-xl overflow-hidden bg-starflix-surface border border-starflix-text/15 shadow-2xl shadow-black/70 transition-transform duration-300 hover:scale-[1.02] motion-reduce:transition-none motion-reduce:hover:scale-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
              >
                <img
                  src={currentMovie.poster}
                  alt={`Póster de ${currentMovie.title}`}
                  loading="eager"
                  decoding="async"
                  width={400}
                  height={600}
                  onError={() => markPosterFailed(currentMovie.poster)}
                  className="w-full h-full object-cover"
                />
                <div
                  aria-hidden="true"
                  className="absolute inset-0 bg-gradient-to-t from-black/25 via-transparent to-transparent pointer-events-none"
                />
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Bottom carousel controls bar */}
      {hasMultiple && (
        <div className="starflix-container relative z-10 pb-6 md:pb-8 flex flex-wrap items-center justify-between gap-4">
          {/* Controles anterior/siguiente e indicadores (abajo a la izquierda) */}
          <div className="flex items-center gap-4">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={goPrev}
                aria-label="Película anterior"
                className="w-11 h-11 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text inline-flex items-center justify-center hover:border-starflix-accent hover:text-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer"
              >
                <ChevronLeft className="w-5 h-5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={goNext}
                aria-label="Película siguiente"
                className="w-11 h-11 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text inline-flex items-center justify-center hover:border-starflix-accent hover:text-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent cursor-pointer"
              >
                <ChevronRight className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>

            <div className="flex items-center gap-3">
              <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Seleccionar película destacada">
                {movies.map((movie, index) => {
                  const isCurrent = index === safeIndex
                  return (
                    <button
                      key={movie.id}
                      type="button"
                      onClick={() => goToSlide(index)}
                      aria-label={`Ver destacada ${index + 1}: ${movie.title}`}
                      aria-current={isCurrent ? 'true' : undefined}
                      className="min-h-11 py-4 px-0.5 inline-flex items-center focus:outline-none group cursor-pointer"
                    >
                      <span
                        className={`relative block h-1.5 rounded-full overflow-hidden transition-all motion-reduce:transition-none group-focus-visible:ring-2 group-focus-visible:ring-starflix-accent ${
                          isCurrent
                            ? 'w-12 bg-starflix-muted/50'
                            : 'w-4 bg-starflix-muted/60 group-hover:bg-starflix-text-secondary'
                        }`}
                      >
                        {isCurrent && (
                          <span
                            key={`progress-${safeIndex}`}
                            style={
                              canAutoplay
                                ? { animationDuration: `${AUTOPLAY_INTERVAL_MS}ms` }
                                : undefined
                            }
                            className={`absolute inset-0 rounded-full bg-starflix-accent ${
                              canAutoplay ? 'hero-progress-bar' : ''
                            }`}
                          />
                        )}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          {/* Etiqueta de contexto (abajo a la derecha) */}
          <p className="font-metadata text-xs uppercase tracking-wider text-starflix-text-secondary hidden sm:block">
            {primaryGenreLabel ? `Destacada · ${primaryGenreLabel}` : 'Destacada del catálogo'}
          </p>
        </div>
      )}
    </section>
  )
}
