import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ReviewForm } from './ReviewForm'
import { Header } from '../layout/Header'
import { UserProvider } from '../../context/UserProvider'
import { ACTIVE_USER_STORAGE_KEY } from '../../context/userContext'
import { ApiRequestError } from '../../api/client'
import * as interactionsApi from '../../api/interactions'
import { queryMockMovieReviews, resetMockReviews } from '../../mocks/catalog'

const MOVIE_ID = '64f000000000000000000002'
const MOVIE_TITLE = 'The Quiet Town'

function renderReviewForm(props?: {
  movieId?: string
  movieTitle?: string
  disabled?: boolean
  disabledReason?: string
  withHeader?: boolean
}) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <UserProvider>
        <MemoryRouter>
          {props?.withHeader && <Header />}
          <ReviewForm
            movieId={props?.movieId ?? MOVIE_ID}
            movieTitle={props?.movieTitle ?? MOVIE_TITLE}
            disabled={props?.disabled}
            disabledReason={props?.disabledReason}
          />
        </MemoryRouter>
      </UserProvider>
    </QueryClientProvider>,
  )
}

function seedActiveUser(id = 'usr_0005', displayName = 'Elena Paz') {
  window.localStorage.setItem(ACTIVE_USER_STORAGE_KEY, JSON.stringify({ id, displayName }))
}

beforeEach(() => {
  window.localStorage.clear()
  resetMockReviews()
})

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
  resetMockReviews()
})

describe('ReviewForm', () => {
  it('prompts to choose an identity when no active user is selected and opens UserMenu', async () => {
    const user = userEvent.setup()
    renderReviewForm({ withHeader: true })

    expect(screen.getByText(/elegí un usuario para votar y comentar/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /^elegir usuario$/i }))

    expect(
      await screen.findByRole('dialog', { name: /selector de identidad de usuario/i }),
    ).toBeInTheDocument()
  })

  it('requires a rating between 1 and 5 before submitting', async () => {
    const user = userEvent.setup()
    seedActiveUser()
    const submitSpy = vi.spyOn(interactionsApi, 'submitInteraction')

    renderReviewForm()

    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(
      screen.getByText(/elegí una calificación entre 1 y 5 estrellas antes de enviar/i),
    ).toBeInTheDocument()
    expect(submitSpy).not.toHaveBeenCalled()
  })

  it('submits rating and comment, shows queued confirmation and persists in mock reviews', async () => {
    const user = userEvent.setup()
    seedActiveUser('usr_0005', 'Elena Paz')
    const submitSpy = vi.spyOn(interactionsApi, 'submitInteraction')

    renderReviewForm()

    await user.click(screen.getByRole('radio', { name: /4 estrellas/i }))
    await user.type(
      screen.getByLabelText(/comentario \(opcional\)/i),
      'Muy buen suspenso de principio a fin.',
    )
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    await waitFor(() => {
      expect(submitSpy).toHaveBeenCalledWith(
        {
          movieId: MOVIE_ID,
          userId: 'usr_0005',
          rating: 4,
          comment: 'Muy buen suspenso de principio a fin.',
        },
        expect.anything(),
      )
    })

    expect(
      await screen.findByText(/recibimos tu reseña.*quedó encolada para publicación/i),
    ).toBeInTheDocument()
    expect(screen.getByText(/calificación 4\/5/i)).toBeInTheDocument()

    // Comment textarea cleared after successful queue acceptance
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toHaveValue('')

    // Simulated worker persisted the review for this movie
    const reviews = queryMockMovieReviews(MOVIE_ID)
    expect(reviews.total).toBe(1)
    expect(reviews.items[0]).toMatchObject({
      userId: 'usr_0005',
      rating: 4,
      comment: 'Muy buen suspenso de principio a fin.',
    })
  })

  it('allows submitting a rating without comment (optional comment) and upserts on second vote', async () => {
    const user = userEvent.setup()
    seedActiveUser('usr_0005', 'Elena Paz')
    renderReviewForm()

    // First vote: 3 stars, no comment
    await user.click(screen.getByRole('radio', { name: /3 estrellas/i }))
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(
      await screen.findByText(/recibimos tu reseña.*quedó encolada para publicación/i),
    ).toBeInTheDocument()
    expect(queryMockMovieReviews(MOVIE_ID).total).toBe(1)

    // Second vote by same user on same movie: updates existing review instead of duplicating
    await user.click(screen.getByRole('radio', { name: /5 estrellas/i }))
    await user.type(screen.getByLabelText(/comentario \(opcional\)/i), 'Al reverla me encantó.')
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(await screen.findByText(/calificación 5\/5/i)).toBeInTheDocument()

    const reviews = queryMockMovieReviews(MOVIE_ID)
    expect(reviews.total).toBe(1)
    expect(reviews.items[0]).toMatchObject({
      userId: 'usr_0005',
      rating: 5,
      comment: 'Al reverla me encantó.',
    })
  })

  it('shows paused message on 423 Locked error and keeps the typed comment intact', async () => {
    const user = userEvent.setup()
    seedActiveUser()
    vi.spyOn(interactionsApi, 'submitInteraction').mockRejectedValueOnce(
      new ApiRequestError(423, 'SYSTEM_CURATING', 'Curación en curso'),
    )

    renderReviewForm()

    await user.click(screen.getByRole('radio', { name: /5 estrellas/i }))
    await user.type(
      screen.getByLabelText(/comentario \(opcional\)/i),
      'Comentario que no debe perderse',
    )
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/pausada mientras el catálogo/i)
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toHaveValue(
      'Comentario que no debe perderse',
    )
  })

  it('disables controls and displays reason when disabled prop is true', () => {
    seedActiveUser()
    renderReviewForm({
      disabled: true,
      disabledReason: 'Esperando a que finalice la curación inicial.',
    })

    expect(
      screen.getByText(/esperando a que finalice la curación inicial/i),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toBeDisabled()
  })
})
