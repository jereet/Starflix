import type React from 'react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { SearchX } from 'lucide-react'
import { DEFAULT_MOVIES_PAGE_SIZE, fetchMovies } from '../api/catalog'
import { GENRE_OPTIONS, getGenreLabel } from '../mocks/catalog'
import { Chip } from '../components/ui/Chip'
import { EmptyState } from '../components/ui/EmptyState'
import { ErrorState } from '../components/ui/ErrorState'
import { Pagination } from '../components/ui/Pagination'
import { PosterCard } from '../components/ui/PosterCard'
import { SearchField } from '../components/ui/SearchField'
import { MoviesGridSkeleton } from '../components/ui/Skeleton'

const SEARCH_DEBOUNCE_MS = 250

function parsePageParam(raw: string | null): number {
  if (!raw) return 1
  const parsed = Number.parseInt(raw, 10)
  return Number.isFinite(parsed) && parsed >= 1 ? parsed : 1
}

function parseGenresParam(raw: string | null): string[] {
  if (!raw) return []
  const seen = new Set<string>()
  const result: string[] = []
  for (const token of raw.split(',')) {
    const trimmed = token.trim()
    if (!trimmed) continue
    const lower = trimmed.toLowerCase()
    if (seen.has(lower)) continue
    seen.add(lower)
    result.push(trimmed)
  }
  return result
}

function formatGenresSummary(genres: string[]): string {
  const labels = genres.map(getGenreLabel)
  if (labels.length <= 1) return labels[0] ?? ''
  if (labels.length === 2) return `${labels[0]} o ${labels[1]}`
  return `${labels.slice(0, -1).join(', ')} o ${labels[labels.length - 1]}`
}

export const MoviesPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams()

  const activeQuery = (searchParams.get('q') ?? '').trim()
  const rawGenreParam = searchParams.get('genre')
  const activeGenres = useMemo(() => parseGenresParam(rawGenreParam), [rawGenreParam])
  const activeGenreParam = activeGenres.join(',')
  const page = parsePageParam(searchParams.get('page'))

  const [searchState, setSearchState] = useState({ synced: activeQuery, value: activeQuery })
  const searchInput = searchState.synced === activeQuery ? searchState.value : activeQuery

  const setSearchInput = (nextValue: string) => {
    setSearchState({ synced: activeQuery, value: nextValue })
  }

  // Debounce typing into URL ?q= parameter and reset page to 1
  useEffect(() => {
    const trimmed = searchInput.trim()
    if (trimmed === activeQuery) return

    const timer = window.setTimeout(() => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          if (trimmed) {
            next.set('q', trimmed)
          } else {
            next.delete('q')
          }
          next.delete('page')
          return next
        },
        { replace: true },
      )
    }, SEARCH_DEBOUNCE_MS)

    return () => window.clearTimeout(timer)
  }, [searchInput, activeQuery, setSearchParams])

  const genreChips = useMemo(() => {
    const known = new Set(GENRE_OPTIONS.map((option) => option.value.toLowerCase()))
    const extras = activeGenres
      .filter((genre) => !known.has(genre.toLowerCase()))
      .map((genre) => ({ value: genre, label: getGenreLabel(genre) }))
    return extras.length > 0 ? [...GENRE_OPTIONS, ...extras] : GENRE_OPTIONS
  }, [activeGenres])

  const { data, isPending, isError, error, refetch, isFetching } = useQuery({
    queryKey: [
      'movies',
      {
        page,
        limit: DEFAULT_MOVIES_PAGE_SIZE,
        q: activeQuery,
        genre: activeGenreParam,
      },
    ],
    queryFn: ({ signal }) =>
      fetchMovies(
        {
          page,
          limit: DEFAULT_MOVIES_PAGE_SIZE,
          q: activeQuery || undefined,
          genre: activeGenreParam || undefined,
        },
        signal,
      ),
    placeholderData: keepPreviousData,
  })

  const handleSearchSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = searchInput.trim()
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (trimmed) {
        next.set('q', trimmed)
      } else {
        next.delete('q')
      }
      next.delete('page')
      return next
    })
  }

  const handleClearSearch = () => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      next.delete('q')
      next.delete('page')
      return next
    })
  }

  const handleGenreToggle = (genreValue: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (!genreValue) {
        next.delete('genre')
      } else {
        const current = parseGenresParam(prev.get('genre'))
        const exists = current.some(
          (item) => item.toLowerCase() === genreValue.toLowerCase(),
        )
        const updated = exists
          ? current.filter((item) => item.toLowerCase() !== genreValue.toLowerCase())
          : [...current, genreValue]

        if (updated.length === 0) {
          next.delete('genre')
        } else {
          next.set('genre', updated.join(','))
        }
      }
      next.delete('page')
      return next
    })
  }

  const handlePageChange = (nextPage: number) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      if (nextPage <= 1) {
        next.delete('page')
      } else {
        next.set('page', String(nextPage))
      }
      return next
    })

    if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      const prefersReducedMotion =
        typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches
      window.scrollTo({ top: 0, behavior: prefersReducedMotion ? 'auto' : 'smooth' })
    }
  }

  const handleResetFilters = () => {
    setSearchInput('')
    setSearchParams(new URLSearchParams())
  }

  const hasActiveFilters = Boolean(activeQuery || activeGenres.length > 0)
  const movies = data?.items ?? []
  const total = data?.total ?? 0
  const totalPages = data?.totalPages ?? 0

  return (
    <div className="starflix-container py-8 md:py-12 flex-1 min-w-0">
      {/* Header */}
      <header className="max-w-2xl mb-8">
        <h1 className="font-page-title text-starflix-text mb-2">
          Encontrá tu próxima favorita
        </h1>
        <p className="text-sm text-starflix-text-secondary">
          Explorá el catálogo completo de Starflix con búsqueda por título, filtros por género y
          navegación paginada.
        </p>
      </header>

      {/* Search bar */}
      <form
        onSubmit={handleSearchSubmit}
        role="search"
        aria-label="Buscar películas en el catálogo"
        className="flex flex-col sm:flex-row gap-4 mb-6"
      >
        <SearchField
          value={searchInput}
          onChange={setSearchInput}
          onClear={handleClearSearch}
          placeholder="Buscar por título..."
        />
      </form>

      {/* Genre Filter Chips (OR multi-select) */}
      <div
        className="flex flex-wrap gap-2 mb-8"
        role="group"
        aria-label="Filtro por género"
      >
        <Chip
          label="Todos"
          active={activeGenres.length === 0}
          onClick={() => handleGenreToggle('')}
        />
        {genreChips.map((genre) => {
          const isSelected = activeGenres.some(
            (item) => item.toLowerCase() === genre.value.toLowerCase(),
          )
          return (
            <Chip
              key={genre.value}
              label={genre.label}
              active={isSelected}
              onClick={() => handleGenreToggle(genre.value)}
            />
          )
        })}
      </div>

      {/* Results summary & reset */}
      {!isPending && !isError && (
        <div
          className="flex flex-wrap items-center justify-between gap-3 mb-6 min-h-7"
          aria-live="polite"
        >
          <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
            {total === 0
              ? 'Sin coincidencias'
              : `${total} ${total === 1 ? 'película' : 'películas'}`}
            {activeQuery ? ` para “${activeQuery}”` : ''}
            {activeGenres.length > 0 ? ` en ${formatGenresSummary(activeGenres)}` : ''}
            {isFetching ? ' · Actualizando…' : ''}
          </p>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleResetFilters}
              className="text-xs font-semibold text-starflix-text-secondary hover:text-starflix-text transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent rounded px-2 py-1"
            >
              Limpiar filtros
            </button>
          )}
        </div>
      )}

      {/* Main Content States */}
      {isPending ? (
        <MoviesGridSkeleton count={DEFAULT_MOVIES_PAGE_SIZE} />
      ) : isError ? (
        <ErrorState
          message={
            error instanceof Error
              ? error.message
              : 'Ocurrió un error al consultar el catálogo.'
          }
          onRetry={() => {
            void refetch()
          }}
        />
      ) : movies.length === 0 ? (
        page > 1 && total > 0 ? (
          <EmptyState
            title="No hay películas en esta página"
            description={`La página ${page} supera los resultados disponibles (${totalPages} ${
              totalPages === 1 ? 'página' : 'páginas'
            }).`}
            actionLabel="Volver a la página 1"
            onAction={() => handlePageChange(1)}
          />
        ) : hasActiveFilters ? (
          <EmptyState
            icon={<SearchX className="w-10 h-10 stroke-[1.5]" />}
            title="No encontramos resultados"
            description="Probá con otro título o limpiá los filtros de género para ver todo el catálogo."
            actionLabel="Limpiar filtros"
            onAction={handleResetFilters}
          />
        ) : (
          <EmptyState
            title="Todavía no hay películas cargadas"
            description="El catálogo no tiene títulos disponibles en este momento."
          />
        )
      ) : (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-6">
            {movies.map((movie) => (
              <PosterCard key={movie.id} movie={movie} />
            ))}
          </div>

          <Pagination
            page={page}
            totalPages={totalPages}
            totalItems={total}
            onPageChange={handlePageChange}
          />
        </>
      )}
    </div>
  )
}
