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
