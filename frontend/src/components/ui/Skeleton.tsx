import type React from 'react'

export const PosterCardSkeleton: React.FC = () => (
  <div className="flex flex-col" aria-hidden="true">
    <div className="aspect-[2/3] w-full rounded-xl bg-starflix-surface border border-starflix-muted/20 animate-pulse motion-reduce:animate-none" />
    <div className="pt-2 px-1 flex items-center justify-between gap-2">
      <div className="h-3.5 w-2/3 rounded bg-starflix-surface animate-pulse motion-reduce:animate-none" />
      <div className="h-3.5 w-8 rounded bg-starflix-surface animate-pulse motion-reduce:animate-none" />
    </div>
  </div>
)

export interface MoviesGridSkeletonProps {
  count?: number
}

export const MoviesGridSkeleton: React.FC<MoviesGridSkeletonProps> = ({ count = 12 }) => (
  <div
    role="status"
    aria-label="Cargando películas"
    className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 gap-6"
  >
    {Array.from({ length: count }, (_, index) => (
      <PosterCardSkeleton key={index} />
    ))}
    <span className="sr-only">Cargando películas del catálogo…</span>
  </div>
)

export interface ReviewsListSkeletonProps {
  count?: number
}

export const ReviewsListSkeleton: React.FC<ReviewsListSkeletonProps> = ({ count = 3 }) => (
  <div role="status" aria-label="Cargando reseñas" className="space-y-4">
    {Array.from({ length: count }, (_, index) => (
      <div
        key={index}
        aria-hidden="true"
        className="p-5 rounded-xl bg-starflix-surface border border-starflix-muted/20 space-y-3 animate-pulse motion-reduce:animate-none"
      >
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-full bg-starflix-bg" />
            <div className="space-y-1.5">
              <div className="h-3.5 w-32 rounded bg-starflix-bg" />
              <div className="h-3 w-24 rounded bg-starflix-bg" />
            </div>
          </div>
          <div className="h-6 w-14 rounded-full bg-starflix-bg" />
        </div>
        <div className="space-y-2">
          <div className="h-3.5 w-full rounded bg-starflix-bg" />
          <div className="h-3.5 w-4/5 rounded bg-starflix-bg" />
        </div>
      </div>
    ))}
    <span className="sr-only">Cargando reseñas…</span>
  </div>
)

export const MovieDetailSkeleton: React.FC = () => (
  <div role="status" aria-label="Cargando detalle de película" className="flex-1 flex flex-col">
    <div
      aria-hidden="true"
      className="w-full min-h-[360px] md:min-h-[460px] bg-starflix-surface/50 border-b border-starflix-muted/30"
    >
      <div className="starflix-container py-8 md:py-12 flex flex-col md:flex-row gap-8 items-start md:items-end animate-pulse motion-reduce:animate-none">
        <div className="w-40 sm:w-48 aspect-[2/3] rounded-xl bg-starflix-surface border border-starflix-muted/20 shrink-0" />
        <div className="flex-1 space-y-4 w-full max-w-2xl">
          <div className="h-3.5 w-36 rounded bg-starflix-surface" />
          <div className="h-10 w-3/4 rounded bg-starflix-surface" />
          <div className="h-4 w-1/2 rounded bg-starflix-surface" />
          <div className="flex gap-3 pt-2">
            <div className="h-12 w-40 rounded-md bg-starflix-surface" />
            <div className="h-12 w-36 rounded-md bg-starflix-surface" />
          </div>
        </div>
      </div>
    </div>

    <div
      aria-hidden="true"
      className="starflix-container py-10 grid grid-cols-1 md:grid-cols-3 gap-10 animate-pulse motion-reduce:animate-none"
    >
      <div className="md:col-span-2 space-y-6">
        <div className="h-7 w-40 rounded bg-starflix-surface" />
        <div className="space-y-2.5">
          <div className="h-4 w-full rounded bg-starflix-surface" />
          <div className="h-4 w-full rounded bg-starflix-surface" />
          <div className="h-4 w-2/3 rounded bg-starflix-surface" />
        </div>
      </div>
      <div className="h-56 rounded-xl bg-starflix-surface border border-starflix-muted/20" />
    </div>
    <span className="sr-only">Cargando ficha de la película…</span>
  </div>
)
