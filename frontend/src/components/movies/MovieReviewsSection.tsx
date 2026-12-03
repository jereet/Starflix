import type React from 'react'
import { MessageSquare, Sparkles, Star, User } from 'lucide-react'
import type { PaginatedResponse, Review } from '../../types/catalog'
import { EmptyState } from '../ui/EmptyState'
import { ErrorState } from '../ui/ErrorState'
import { Pagination } from '../ui/Pagination'
import { ReviewsListSkeleton } from '../ui/Skeleton'

export interface MovieReviewsSectionProps {
  data?: PaginatedResponse<Review>
  page: number
  isPending: boolean
  isFetching: boolean
  isError: boolean
  errorMessage?: string
  onPageChange: (nextPage: number) => void
  onRetry: () => void
}

function formatReviewDate(isoDate: string): string {
  const parsed = new Date(isoDate)
  if (Number.isNaN(parsed.getTime())) return isoDate
  return new Intl.DateTimeFormat('es-AR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
  }).format(parsed)
}

export const MovieReviewsSection: React.FC<MovieReviewsSectionProps> = ({
  data,
  page,
  isPending,
  isFetching,
  isError,
  errorMessage,
  onPageChange,
  onRetry,
}) => {
  const reviews = data?.items ?? []
  const total = data?.total ?? 0
  const totalPages = data?.totalPages ?? 0

  return (
    <section
      id="reviews"
      aria-labelledby="reviews-heading"
      className="pt-8 border-t border-starflix-muted/30 scroll-mt-24"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2 mb-6">
        <div>
          <h2 id="reviews-heading" className="font-section-title text-starflix-text">
            Reseñas de la comunidad
          </h2>
          {!isPending && !isError && (
            <p className="font-metadata text-xs text-starflix-text-secondary mt-1 tabular-nums">
              {total === 0
                ? 'Sin reseñas registradas'
                : `${total} ${total === 1 ? 'reseña' : 'reseñas'} · Ordenadas por fecha más reciente`}
              {isFetching ? ' · Actualizando…' : ''}
            </p>
          )}
        </div>
      </div>

      {isPending ? (
        <ReviewsListSkeleton count={3} />
      ) : isError ? (
        <ErrorState
          title="No pudimos cargar las reseñas"
          message={errorMessage ?? 'Ocurrió un error al consultar las reseñas de esta película.'}
          onRetry={onRetry}
        />
      ) : reviews.length === 0 ? (
        page > 1 && total > 0 ? (
          <EmptyState
            icon={<MessageSquare className="w-10 h-10 stroke-[1.5]" />}
            title="No hay reseñas en esta página"
            description={`Esta película tiene ${totalPages} ${
              totalPages === 1 ? 'página' : 'páginas'
            } de reseñas disponibles.`}
            actionLabel="Volver a la página 1"
            onAction={() => onPageChange(1)}
          />
        ) : (
          <EmptyState
            icon={<MessageSquare className="w-10 h-10 stroke-[1.5]" />}
            title="Todavía no hay reseñas"
            description="Esta película aún no tiene reseñas históricas registradas en el catálogo."
          />
        )
      ) : (
        <>
          <ol className="space-y-4">
            {reviews.map((review) => (
              <li
                key={review.id}
                className="p-5 rounded-xl bg-starflix-surface border border-starflix-border space-y-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className="w-8 h-8 rounded-full bg-starflix-accent/20 border border-starflix-accent/40 flex items-center justify-center text-starflix-text shrink-0"
                      aria-hidden="true"
                    >
                      <User className="w-4 h-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-starflix-text truncate">
                        {review.userName || review.userId}
                      </p>
                      <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                        {review.userId} ·{' '}
                        <time dateTime={review.date}>{formatReviewDate(review.date)}</time>
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    {review.llmInference?.applied && (
                      <span
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-starflix-accent/20 border border-starflix-accent/40 text-starflix-text"
                        title={
                          review.llmInference.justification ??
                          'Calificación inferida automáticamente por LLM'
                        }
                      >
                        <Sparkles className="w-3 h-3 text-starflix-accent" aria-hidden="true" />
                        <span>Rating inferido</span>
                      </span>
                    )}

                    {review.rating !== null ? (
                      <span
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-starflix-bg border border-starflix-border text-starflix-accent tabular-nums"
                        aria-label={`Calificación ${review.rating} de 5`}
                      >
                        <Star className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                        <span>{review.rating}/5</span>
                      </span>
                    ) : (
                      <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-starflix-bg border border-starflix-border text-starflix-text-secondary">
                        Sin puntaje
                      </span>
                    )}
                  </div>
                </div>

                {review.comment ? (
                  <p className="font-body text-sm text-starflix-text/80">{review.comment}</p>
                ) : (
                  <p className="font-body text-sm italic text-starflix-text-secondary">
                    Sin comentario escrito.
                  </p>
                )}
              </li>
            ))}
          </ol>

          <Pagination
            page={page}
            totalPages={totalPages}
            totalItems={total}
            onPageChange={onPageChange}
            ariaLabel="Paginación de reseñas"
            itemLabelSingular="reseña"
            itemLabelPlural="reseñas"
          />
        </>
      )}
    </section>
  )
}
