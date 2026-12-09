import type React from 'react'
import { useId, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Lock,
  Send,
  Star,
  User as UserIcon,
} from 'lucide-react'
import {
  fetchUserInteraction,
  submitInteraction,
  userInteractionQueryKey,
} from '../../api/interactions'
import { isLockedError } from '../../api/client'
import { useNotifications } from '../../context/notificationsContext'
import { useActiveUser } from '../../context/userContext'
import { useReportLocked } from '../../hooks/useReportLocked'
import type { Review } from '../../types/catalog'
import { formatReviewDate } from '../../utils/format'
import type {
  InteractionAcceptedResponse,
  UserInteractionResponse,
} from '../../types/interaction'

// Tope del contrato de `POST /api/interactions`.
const MAX_COMMENT_LENGTH = 2000

const RATING_LABELS: Record<number, string> = {
  1: 'Muy mala',
  2: 'Regular',
  3: 'Buena',
  4: 'Muy buena',
  5: 'Excelente',
}

const BLOCKED_REASON =
  'La emisión de reseñas y valoraciones todavía no está habilitada. Te avisaremos arriba de la página cuando esté disponible.'

export interface ReviewFormProps {
  movieId: string
  movieTitle: string
}

/**
 * Remonta el formulario por película y usuario activo: al cambiar de usuario se descarta
 * lo cargado (puntaje, comentario, confirmación de envío) y se precarga la reseña del nuevo.
 */
export const ReviewForm: React.FC<ReviewFormProps> = (props) => {
  const { activeUser } = useActiveUser()
  return <ReviewFormContent key={`${props.movieId}:${activeUser?.id ?? ''}`} {...props} />
}

const ReviewFormContent: React.FC<ReviewFormProps> = ({ movieId, movieTitle }) => {
  const { activeUser, openUserMenu } = useActiveUser()
  const { isBlocked } = useNotifications()
  const queryClient = useQueryClient()
  const activeUserId = activeUser?.id ?? null
  const interactionsBlocked = isBlocked('interactions')

  const commentId = useId()
  const headingId = useId()
  const starButtonRefs = useRef<Array<HTMLButtonElement | null>>([])

  const [rating, setRating] = useState<number>(0)
  const [hoveredRating, setHoveredRating] = useState<number>(0)
  const [comment, setComment] = useState('')
  const [validationError, setValidationError] = useState<string | null>(null)
  const [sentReceipt, setSentReceipt] = useState<InteractionAcceptedResponse | null>(null)
  const [prefilledKey, setPrefilledKey] = useState<string | null>(null)

  // Reseña vigente del usuario activo para esta película (GET /api/interactions).
  const interactionQuery = useQuery({
    queryKey: userInteractionQueryKey(movieId, activeUserId),
    queryFn: ({ signal }) => fetchUserInteraction(movieId, activeUserId ?? '', signal),
    enabled: Boolean(activeUserId) && !interactionsBlocked,
    staleTime: 0,
  })

  const probeInteractions = (signal: AbortSignal) =>
    fetchUserInteraction(movieId, activeUserId ?? '', signal)

  const mutation = useMutation({
    mutationFn: submitInteraction,
    onSuccess: (receipt) => {
      setSentReceipt(receipt)
      setValidationError(null)
      setHoveredRating(0)
      setRating(receipt.rating)
      setComment(receipt.comment)

      const previous = queryClient.getQueryData<UserInteractionResponse>(
        userInteractionQueryKey(receipt.movieId, receipt.userId),
      )?.review
      const sentReview: Review = {
        id: previous?.id ?? receipt.interactionId,
        movieId: receipt.movieId,
        userId: receipt.userId,
        userName: previous?.userName ?? activeUser?.displayName ?? receipt.userId,
        rating: receipt.rating,
        comment: receipt.comment,
        date: receipt.queuedAt,
        source: 'user',
      }
      queryClient.setQueryData<UserInteractionResponse>(
        userInteractionQueryKey(receipt.movieId, receipt.userId),
        { review: sentReview },
      )
      void queryClient.invalidateQueries({ queryKey: ['movie-reviews', movieId] })
    },
  })

  // Un 423 (en el GET o en el POST) deshabilita la sección hasta recargar y activa el aviso.
  useReportLocked('interactions', interactionQuery.error, probeInteractions)
  useReportLocked('interactions', mutation.error, probeInteractions)

  const ownReview = interactionQuery.data?.review ?? null
  const currentKey = activeUserId ? `${movieId}:${activeUserId}` : null

  // Precarga el formulario con la reseña existente (una vez por película/usuario),
  // ajustando el estado durante el render en lugar de usar un efecto.
  if (currentKey && prefilledKey !== currentKey && interactionQuery.isSuccess) {
    setPrefilledKey(currentKey)
    if (ownReview) {
      if (ownReview.rating !== null) setRating(ownReview.rating)
      setComment(ownReview.comment ?? '')
    }
  }

  const activeStarValue = hoveredRating || rating
  const submitLocked = isLockedError(mutation.error)
  const isBlockedSection =
    interactionsBlocked || isLockedError(interactionQuery.error) || submitLocked
  const isFormDisabled = isBlockedSection || mutation.isPending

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
    if (isBlockedSection || !activeUser || mutation.isPending) return

    if (rating < 1 || rating > 5) {
      setValidationError('Elegí una calificación entre 1 y 5 estrellas antes de enviar.')
      return
    }

    setValidationError(null)
    setSentReceipt(null)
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

      {/* Sección bloqueada por 423: queda deshabilitada hasta recargar la página */}
      {isBlockedSection && activeUser && !submitLocked && (
        <div className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-start gap-3">
          <Lock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
          <p className="text-xs text-starflix-text-secondary">{BLOCKED_REASON}</p>
        </div>
      )}

      {/* Reseña vigente del usuario activo */}
      {activeUser && ownReview && (
        <article
          aria-labelledby={`${headingId}-own`}
          className="p-4 rounded-lg bg-starflix-bg border border-starflix-accent/40 space-y-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3
              id={`${headingId}-own`}
              className="font-card-title text-sm uppercase tracking-wide text-starflix-text"
            >
              Tu reseña
            </h3>
            <div className="flex items-center gap-3">
              {ownReview.rating !== null ? (
                <span
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-starflix-surface border border-starflix-border text-starflix-accent tabular-nums"
                  aria-label={`Tu calificación: ${ownReview.rating} de 5`}
                >
                  <Star className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                  <span>{ownReview.rating}/5</span>
                </span>
              ) : (
                <span className="text-xs text-starflix-text-secondary">Sin puntaje</span>
              )}
              {ownReview.date && (
                <time
                  dateTime={ownReview.date}
                  className="font-metadata text-xs text-starflix-text-secondary tabular-nums"
                >
                  {formatReviewDate(ownReview.date)}
                </time>
              )}
            </div>
          </div>
          {ownReview.comment.trim() ? (
            <p className="font-body text-sm text-starflix-text/80">{ownReview.comment}</p>
          ) : (
            <p className="text-xs text-starflix-text-secondary">Sin comentario.</p>
          )}
        </article>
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
              {submitLocked ? (
                <Lock className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
              ) : (
                <AlertTriangle
                  className="w-4 h-4 text-amber-400 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
              )}
              <p className="text-xs text-starflix-text-secondary">
                {submitLocked
                  ? 'No pudimos enviar tu reseña: las interacciones todavía no están habilitadas. Te avisaremos arriba de la página cuando estén disponibles.'
                  : mutation.error instanceof Error
                    ? mutation.error.message
                    : 'No pudimos enviar tu reseña. Intentá nuevamente.'}
              </p>
            </div>
          )}

          {/* Estado de envío y confirmación */}
          <div aria-live="polite" aria-atomic="true">
            {mutation.isPending && (
              <div className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-center gap-3">
                <Clock
                  className="w-4 h-4 text-starflix-accent shrink-0 animate-pulse motion-reduce:animate-none"
                  aria-hidden="true"
                />
                <p className="text-xs text-starflix-text-secondary">
                  Enviando tu reseña…
                </p>
              </div>
            )}

            {sentReceipt && !mutation.isPending && (
              <div className="p-4 rounded-lg bg-starflix-bg border border-starflix-border flex items-start gap-3">
                <CheckCircle2
                  className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <div className="space-y-0.5">
                  <p className="text-xs font-semibold text-emerald-400">
                    ¡Listo! Tu reseña se envió correctamente.
                  </p>
                  <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                    Calificación {sentReceipt.rating}/5
                    {sentReceipt.comment ? ' · con comentario' : ' · sin comentario'}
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
