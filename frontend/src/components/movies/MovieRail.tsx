import type React from 'react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Lock } from 'lucide-react'
import type { Movie } from '../../types/catalog'
import { ApiRequestError } from '../../api/client'
import { EmptyState } from '../ui/EmptyState'
import { ErrorState } from '../ui/ErrorState'
import { PosterCard } from '../ui/PosterCard'
import { PosterCardSkeleton } from '../ui/Skeleton'

export interface MovieRailProps {
  id?: string
  title: string
  subtitle?: string
  headerAction?: React.ReactNode
  movies: Movie[]
  isPending: boolean
  isError: boolean
  error?: unknown
  onRetry?: () => void
  disabled?: boolean
  disabledReason?: string
  hideWhenEmpty?: boolean
  emptyTitle?: string
  emptyDescription?: string
  className?: string
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  )
}

export const MovieRail: React.FC<MovieRailProps> = ({
  id,
  title,
  subtitle,
  headerAction,
  movies,
  isPending,
  isError,
  error,
  onRetry,
  disabled = false,
  disabledReason = 'Las recomendaciones se habilitarán automáticamente cuando finalice la curación e indexación del catálogo.',
  hideWhenEmpty = false,
  emptyTitle = 'No hay títulos disponibles por ahora',
  emptyDescription = 'Volvé a intentar más tarde o explorá el catálogo completo.',
  className = '',
}) => {
  const headingId = useId()
  const trackRef = useRef<HTMLDivElement>(null)
  const [scrollState, setScrollState] = useState({ canLeft: false, canRight: true })

  const isServiceUnavailableError =
    isError &&
    error instanceof ApiRequestError &&
    (error.status === 423 || error.status === 503)

  const isDisabledState = disabled || isServiceUnavailableError

  const updateScrollBounds = useCallback(() => {
    const el = trackRef.current
    if (!el) return
    const maxScrollLeft = el.scrollWidth - el.clientWidth
    if (maxScrollLeft <= 1) {
      setScrollState({ canLeft: false, canRight: false })
      return
    }
    setScrollState({
      canLeft: el.scrollLeft > 4,
      canRight: el.scrollLeft < maxScrollLeft - 4,
    })
  }, [])

  useEffect(() => {
    if (isPending || isDisabledState || isError || movies.length === 0) return
    const el = trackRef.current
    if (!el) return

    const frame = window.requestAnimationFrame(updateScrollBounds)
    el.addEventListener('scroll', updateScrollBounds, { passive: true })
    window.addEventListener('resize', updateScrollBounds)

    return () => {
      window.cancelAnimationFrame(frame)
      el.removeEventListener('scroll', updateScrollBounds)
      window.removeEventListener('resize', updateScrollBounds)
    }
  }, [isPending, isDisabledState, isError, movies.length, updateScrollBounds])

  if (!isPending && !isDisabledState && !isError && movies.length === 0 && hideWhenEmpty) {
    return null
  }

  const scrollTrack = (direction: -1 | 1) => {
    const el = trackRef.current
    if (!el) return
    const step = Math.max(el.clientWidth * 0.75, 360)
    if (typeof el.scrollBy === 'function') {
      el.scrollBy({
        left: direction * step,
        behavior: prefersReducedMotion() ? 'auto' : 'smooth',
      })
    } else {
      el.scrollLeft += direction * step
    }
    updateScrollBounds()
  }

  const handleTrackKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const el = trackRef.current
    if (!el) return

    const links = Array.from(el.querySelectorAll<HTMLAnchorElement>('a[href]'))
    if (links.length === 0) return

    const currentIndex = links.indexOf(document.activeElement as HTMLAnchorElement)

    if (event.key === 'ArrowRight') {
      event.preventDefault()
      const nextIndex = currentIndex < 0 ? 0 : Math.min(links.length - 1, currentIndex + 1)
      links[nextIndex].focus()
      if (typeof links[nextIndex].scrollIntoView === 'function') {
        links[nextIndex].scrollIntoView({
          behavior: prefersReducedMotion() ? 'auto' : 'smooth',
          inline: 'nearest',
          block: 'nearest',
        })
      }
      return
    }

    if (event.key === 'ArrowLeft') {
      event.preventDefault()
      const prevIndex = currentIndex <= 0 ? 0 : currentIndex - 1
      links[prevIndex].focus()
      if (typeof links[prevIndex].scrollIntoView === 'function') {
        links[prevIndex].scrollIntoView({
          behavior: prefersReducedMotion() ? 'auto' : 'smooth',
          inline: 'nearest',
          block: 'nearest',
        })
      }
      return
    }

    if (event.key === 'Home') {
      event.preventDefault()
      links[0].focus()
      return
    }

    if (event.key === 'End') {
      event.preventDefault()
      links[links.length - 1].focus()
    }
  }

  const showArrows = !isPending && !isDisabledState && !isError && movies.length > 0

  return (
    <section
      id={id}
      aria-labelledby={headingId}
      className={`scroll-mt-24 ${className}`}
    >
      {/* Header row with accessible arrow controls */}
      <div className="mb-6 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div className="space-y-1 min-w-0">
          <h2 id={headingId} className="font-section-title text-starflix-text">
            {title}
          </h2>
          {subtitle && (
            <p className="text-sm text-starflix-text-secondary">{subtitle}</p>
          )}
        </div>

        <div className="flex items-center gap-3 flex-wrap">
          {headerAction}

          {showArrows && (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => scrollTrack(-1)}
                disabled={!scrollState.canLeft}
                aria-disabled={!scrollState.canLeft || undefined}
                aria-label={`Desplazar ${title} a la izquierda`}
                className="w-11 h-11 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text inline-flex items-center justify-center hover:border-starflix-accent hover:text-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:border-starflix-border cursor-pointer"
              >
                <ChevronLeft className="w-5 h-5" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => scrollTrack(1)}
                disabled={!scrollState.canRight}
                aria-disabled={!scrollState.canRight || undefined}
                aria-label={`Desplazar ${title} a la derecha`}
                className="w-11 h-11 rounded-md bg-starflix-surface border border-starflix-border text-starflix-text inline-flex items-center justify-center hover:border-starflix-accent hover:text-white transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:border-starflix-border cursor-pointer"
              >
                <ChevronRight className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Content states */}
      {isDisabledState ? (
        <div
          role="status"
          aria-live="polite"
          aria-disabled="true"
          className="p-6 rounded-xl bg-starflix-surface border border-starflix-border opacity-75 flex items-start gap-3"
        >
          <Lock className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1">
            <p className="text-sm font-semibold text-starflix-text">
              Recomendaciones temporalmente deshabilitadas
            </p>
            <p className="text-xs text-starflix-text-secondary">
              {isServiceUnavailableError && error instanceof Error
                ? error.message || disabledReason
                : disabledReason}
            </p>
          </div>
        </div>
      ) : isPending ? (
        <div
          role="status"
          aria-label={`Cargando ${title}`}
          className="flex gap-6 overflow-hidden pb-2"
        >
          {[1, 2, 3, 4, 5, 6].map((slot) => (
            <div key={slot} className="w-[156px] sm:w-[176px] md:w-[196px] shrink-0">
              <PosterCardSkeleton />
            </div>
          ))}
          <span className="sr-only">Cargando {title}…</span>
        </div>
      ) : isError ? (
        <ErrorState
          title={`No pudimos cargar ${title.toLowerCase()}`}
          message={
            error instanceof Error
              ? error.message
              : 'Ocurrió un error al consultar las recomendaciones.'
          }
          onRetry={onRetry}
        />
      ) : movies.length === 0 ? (
        <EmptyState title={emptyTitle} description={emptyDescription} />
      ) : (
        <div
          ref={trackRef}
          role="region"
          aria-label={`Lista horizontal de ${title}`}
          tabIndex={0}
          onKeyDown={handleTrackKeyDown}
          className="starflix-rail-scroll flex gap-6 overflow-x-auto pb-2 snap-x snap-mandatory focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded-xl"
        >
          {movies.map((movie) => (
            <div
              key={movie.id}
              className="w-[156px] sm:w-[176px] md:w-[196px] shrink-0 snap-start"
            >
              <PosterCard movie={movie} />
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
