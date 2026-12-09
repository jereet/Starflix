import type React from 'react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, Star } from 'lucide-react'
import type { Movie } from '../../types/catalog'
import { getGenreLabel } from '../../constants/genres'
import { getMoviePath } from '../../utils/slug'

export interface PosterCardProps {
  movie: Movie
}

export const PosterCard: React.FC<PosterCardProps> = ({ movie }) => {
  const [imageFailed, setImageFailed] = useState(false)
  const hasValidPoster = Boolean(movie.poster && !imageFailed)

  const primaryGenre = movie.genres[0] ? getGenreLabel(movie.genres[0]) : null
  const metadataParts = [
    movie.year !== null ? String(movie.year) : null,
    primaryGenre,
  ].filter((part): part is string => Boolean(part))

  const rating = movie.imdb?.rating ?? null

  return (
    <Link
      to={getMoviePath(movie)}
      state={{ movieId: movie.id }}
      className="group flex flex-col rounded-xl focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
    >
      {/* Poster container: 2:3 aspect ratio and 12px radius */}
      <div className="relative aspect-[2/3] w-full rounded-xl overflow-hidden bg-starflix-surface border border-starflix-muted/30 group-hover:border-starflix-accent transition-all motion-reduce:transition-none">
        {hasValidPoster && movie.poster ? (
          <img
            src={movie.poster}
            alt={`Póster de ${movie.title}`}
            loading="lazy"
            decoding="async"
            width={400}
            height={600}
            onError={() => setImageFailed(true)}
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300 motion-reduce:transition-none motion-reduce:group-hover:scale-100"
          />
        ) : (
          <div
            className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-4 text-center bg-starflix-surface"
            role="img"
            aria-label={`Sin póster disponible para ${movie.title}`}
          >
            <Film
              className="w-10 h-10 text-starflix-muted stroke-[1.25] group-hover:scale-105 transition-transform duration-300 motion-reduce:transition-none motion-reduce:group-hover:scale-100"
              aria-hidden="true"
            />
            <span className="text-xs font-semibold uppercase tracking-wide text-starflix-text-secondary line-clamp-2">
              {movie.title}
            </span>
          </div>
        )}

        {/* Bottom scrim for legibility */}
        <div
          className="absolute inset-0 bg-gradient-to-t from-starflix-bg via-starflix-bg/20 to-transparent opacity-80 pointer-events-none"
          aria-hidden="true"
        />

        {/* Overlay uppercase title */}
        <div className="absolute bottom-3 left-3 right-3 pointer-events-none">
          <p className="font-card-title text-xs uppercase tracking-tight text-starflix-text font-bold line-clamp-1">
            {movie.title}
          </p>
        </div>
      </div>

      {/* Metadata below poster */}
      <div className="pt-2 px-1 min-w-0">
        <div className="font-metadata text-xs text-starflix-text-secondary flex items-center justify-between gap-2">
          <span className="truncate">
            {metadataParts.length > 0 ? metadataParts.join(' • ') : 'Sin metadatos'}
          </span>
          {rating !== null && (
            <span
              className="inline-flex items-center gap-1 text-starflix-accent font-semibold shrink-0 tabular-nums"
              aria-label={`Calificación IMDb ${rating.toFixed(1)}`}
            >
              <Star className="w-3 h-3 fill-current" aria-hidden="true" />
              {rating.toFixed(1)}
            </span>
          )}
        </div>
      </div>
    </Link>
  )
}
