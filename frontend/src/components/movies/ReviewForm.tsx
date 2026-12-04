import type React from 'react'
import { useId, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Lock,
  Send,
  Star,
  User as UserIcon,
} from 'lucide-react'
import { submitInteraction } from '../../api/interactions'
import { ApiRequestError } from '../../api/client'
import { useActiveUser } from '../../context/userContext'
import type { InteractionAcceptedResponse } from '../../types/interaction'

const MAX_COMMENT_LENGTH = 1000

const RATING_LABELS: Record<number, string> = {
  1: 'Muy mala',
  2: 'Regular',
  3: 'Buena',
  4: 'Muy buena',
  5: 'Excelente',
}

export interface ReviewFormProps {
  movieId: string
  movieTitle: string
  disabled?: boolean
  disabledReason?: string
}

export const ReviewForm: React.FC<ReviewFormProps> = ({
  movieId,
  movieTitle,
  disabled = false,
  disabledReason = 'La emisión de reseñas está temporalmente deshabilitada mientras el catálogo finaliza su curación.',
}) => {
  const { activeUser, openUserMenu } = useActiveUser()
  const queryClient = useQueryClient()

  const commentId = useId()
  const headingId = useId()
  const starButtonRefs = useRef<Array<HTMLButtonElement | null>>([])

  const [rating, setRating] = useState<number>(0)
  const [hoveredRating, setHoveredRating] = useState<number>(0)
  const [comment, setComment] = useState('')
  const [validationError, setValidationError] = useState<string | null>(null)
  const [queuedReceipt, setQueuedReceipt] = useState<InteractionAcceptedResponse | null>(null)

  const mutation = useMutation({
    mutationFn: submitInteraction,
    onSuccess: (receipt) => {
      setQueuedReceipt(receipt)
      setValidationError(null)
      setRating(0)
      setHoveredRating(0)
      setComment('')
      void queryClient.invalidateQueries({ queryKey: ['movie-reviews', movieId] })
      void queryClient.invalidateQueries({ queryKey: ['recommendations'] })
    },
  })

  const activeStarValue = hoveredRating || rating
  const isLockedError =
    mutation.error instanceof ApiRequestError && mutation.error.status === 423
  const isFormDisabled = disabled || mutation.isPending

  const handleStarKeyDown = (event: React.KeyboardEvent<HTMLButtonElement>, starValue: number) => {
    if (isFormDisabled) return
    if (event.key === 'ArrowRight' || event.key === 'ArrowUp') {
      event.preventDefault()
      const next = Math.min(5, starValue + 1)
      setRating(next)
      setValidationError(null)
      starButtonRefs.current[next - 1]?.focus()
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowDown') {
      event.preventDefault()
      const prev = Math.max(1, starValue - 1)
      setRating(prev)
      setValidationError(null)
      starButtonRefs.current[prev - 1]?.focus()
    }
  }

  const handleSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (disabled || !activeUser || mutation.isPending) return

    if (rating < 1 || rating > 5) {
      setValidationError('Elegí una calificación entre 1 y 5 estrellas antes de enviar.')
      return
    }

    setValidationError(null)
    setQueuedReceipt(null)
    mutation.mutate({
      movieId,
      userId: activeUser.id,
      rating,
      comment,
    })
  }

  return (
    <section
      aria-labelledby={headingId}
      className="p-6 rounded-xl bg-starflix-surface border border-starflix-border space-y-5"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2 id={headingId} className="font-section-title text-starflix-text">
            Tu calificación y reseña
          </h2>
          <p className="text-xs text-starflix-text-secondary mt-1">
            Calificá <span className="text-starflix-text font-medium">{movieTitle}</span> de 1 a 5
            estrellas. El comentario es opcional.
          </p>
        </div>

        {activeUser && (
          <p className="font-metadata text-xs text-starflix-text-secondary">
            Publicando como{' '}
            <span className="text-starflix-text font-semibold">{activeUser.displayName}</span>{' '}
            <span className="text-starflix-accent tabular-nums">({activeUser.id})</span>
          </p>
        )}
      </div>

      {/* System disabled notice (e.g. cold-start curation in progress) */}
      {disabled && (
        <div
          role="status"
          aria-live="polite"
          className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-start gap-3"
        >
          <Lock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs text-starflix-text-secondary">{disabledReason}</p>
        </div>
      )}

      {/* No active user selected */}
      {!activeUser ? (
        <div className="p-5 rounded-lg bg-starflix-bg border border-starflix-border flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div
              className="w-9 h-9 rounded-full bg-starflix-accent/20 border border-starflix-accent/40 flex items-center justify-center text-starflix-text shrink-0"
              aria-hidden="true"
            >
              <UserIcon className="w-4 h-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-starflix-text">
                Elegí un usuario para votar y comentar
              </p>
              <p className="text-xs text-starflix-text-secondary mt-0.5">
                Las calificaciones y reseñas se registran a nombre de la identidad activa del
                catálogo.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={openUserMenu}
            className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center justify-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent shrink-0 cursor-pointer"
          >
            <UserIcon className="w-4 h-4" aria-hidden="true" />
            <span>Elegir usuario</span>
          </button>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-5">
          {/* Star rating selector (1-5) */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold uppercase tracking-wider text-starflix-text-secondary">
                Calificación (obligatoria)
              </span>
              {activeStarValue > 0 && (
                <span className="font-metadata text-xs text-starflix-accent font-semibold tabular-nums">
                  {activeStarValue}/5 · {RATING_LABELS[activeStarValue]}
                </span>
              )}
            </div>

            <div
              role="radiogroup"
              aria-label="Calificación de 1 a 5 estrellas"
              onMouseLeave={() => setHoveredRating(0)}
              className="inline-flex items-center gap-1"
            >
              {[1, 2, 3, 4, 5].map((starValue) => {
                const isFilled = starValue <= activeStarValue
                const isChecked = rating === starValue
                const isFocusable = isChecked || (rating === 0 && starValue === 1)
                return (
                  <button
                    key={starValue}
                    ref={(el) => {
                      starButtonRefs.current[starValue - 1] = el
                    }}
                    type="button"
                    role="radio"
                    tabIndex={isFocusable ? 0 : -1}
                    aria-checked={isChecked}
                    aria-label={`${starValue} ${starValue === 1 ? 'estrella' : 'estrellas'} — ${RATING_LABELS[starValue]}`}
                    disabled={isFormDisabled}
                    aria-disabled={isFormDisabled || undefined}
                    onMouseEnter={() => !isFormDisabled && setHoveredRating(starValue)}
                    onClick={() => {
                      setRating(starValue)
                      setValidationError(null)
                    }}
                    onKeyDown={(event) => handleStarKeyDown(event, starValue)}
                    className={`w-11 h-11 rounded-lg inline-flex items-center justify-center transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent ${
                      isFormDisabled
                        ? 'opacity-50 cursor-not-allowed'
                        : 'cursor-pointer hover:bg-starflix-bg'
                    }`}
                  >
                    <Star
                      className={`w-6 h-6 transition-colors ${
                        isFilled
                          ? 'text-starflix-accent fill-current'
                          : 'text-starflix-muted'
                      }`}
                      aria-hidden="true"
                    />
                  </button>
                )
              })}
            </div>
          </div>

          {/* Optional comment textarea */}
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <label
                htmlFor={commentId}
                className="text-xs font-semibold uppercase tracking-wider text-starflix-text-secondary"
              >
                Comentario (opcional)
              </label>
              <span className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                {comment.length} / {MAX_COMMENT_LENGTH}
              </span>
            </div>

            <textarea
              id={commentId}
              rows={3}
              maxLength={MAX_COMMENT_LENGTH}
              value={comment}
              disabled={isFormDisabled}
              aria-disabled={isFormDisabled || undefined}
              onChange={(event) => setComment(event.target.value)}
              placeholder="Contá qué te pareció la película..."
              className="w-full rounded-lg p-3.5 bg-starflix-bg border border-starflix-border text-sm text-starflix-text placeholder:text-starflix-muted focus:outline-none focus:border-starflix-accent focus:ring-1 focus:ring-starflix-accent transition-colors disabled:opacity-50 disabled:cursor-not-allowed resize-y"
            />
          </div>

          {/* Client validation message */}
          {validationError && (
            <p
              role="alert"
              className="text-xs font-medium text-amber-400 flex items-center gap-2"
            >
              <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" />
              <span>{validationError}</span>
            </p>
          )}

          {/* Server / network error */}
          {mutation.isError && (
            <div
              role="alert"
              className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-start gap-3"
            >
              {isLockedError ? (
                <Lock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
              ) : (
                <AlertTriangle
                  className="w-4 h-4 text-amber-400 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
              )}
              <p className="text-xs text-starflix-text-secondary">
                {isLockedError
                  ? 'La emisión de reseñas está pausada mientras el catálogo completa su curación. Intentá nuevamente en unos instantes.'
                  : mutation.error instanceof Error
                    ? mutation.error.message
                    : 'No pudimos enviar tu reseña. Intentá nuevamente.'}
              </p>
            </div>
          )}

          {/* Pending / Queued status confirmation */}
          <div aria-live="polite" aria-atomic="true">
            {mutation.isPending && (
              <div className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-center gap-3">
                <Clock
                  className="w-4 h-4 text-starflix-accent shrink-0 animate-pulse motion-reduce:animate-none"
                  aria-hidden="true"
                />
                <p className="text-xs text-starflix-text-secondary">
                  Enviando tu reseña a la cola de procesamiento…
                </p>
              </div>
            )}

            {queuedReceipt && !mutation.isPending && (
              <div className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-start gap-3">
                <CheckCircle2
                  className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <div className="space-y-0.5">
                  <p className="text-xs font-semibold text-emerald-400">
                    ¡Recibimos tu reseña! Quedó encolada para publicación.
                  </p>
                  <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                    Seguimiento: {queuedReceipt.interactionId} · Calificación {queuedReceipt.rating}
                    /5
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Submit button */}
          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <p className="text-xs text-starflix-text-secondary">
              Si ya votaste esta película con este usuario, tu calificación anterior se actualizará.
            </p>
            <button
              type="submit"
              disabled={isFormDisabled}
              aria-disabled={isFormDisabled || undefined}
              className="h-12 px-6 rounded-md bg-starflix-accent text-starflix-text font-semibold inline-flex items-center gap-2 hover:bg-starflix-accent/90 transition-colors shadow-lg shadow-[#732EE1]/25 focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
            >
              <Send className="w-4 h-4" aria-hidden="true" />
              <span>{mutation.isPending ? 'Enviando...' : 'Enviar reseña'}</span>
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
