import type React from 'react'
import { Link } from 'react-router-dom'

export interface GenreTileProps {
  name: string
  genres: readonly string[]
  description: string
}

export const GenreTile: React.FC<GenreTileProps> = ({
  name,
  genres,
  description,
}) => {
  const genreParam = genres.map((genre) => encodeURIComponent(genre)).join(',')

  return (
    <Link
      to={`/movies?genre=${genreParam}`}
      className="group relative p-6 rounded-xl bg-starflix-surface border border-starflix-border hover:border-starflix-accent transition-all duration-200 motion-reduce:transition-none overflow-hidden flex flex-col justify-end min-h-[140px] focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
    >
      <div
        aria-hidden="true"
        className="absolute top-0 right-0 w-24 h-24 bg-starflix-accent/10 rounded-full blur-2xl group-hover:bg-starflix-accent/20 transition-all motion-reduce:transition-none"
      />
      <span className="text-xs font-semibold uppercase tracking-wider text-starflix-accent mb-1">
        {description}
      </span>
      <h3 className="text-lg font-bold text-starflix-text group-hover:text-white transition-colors motion-reduce:transition-none">
        {name} →
      </h3>
    </Link>
  )
}
