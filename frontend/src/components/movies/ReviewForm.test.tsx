import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { ReviewForm } from './ReviewForm'
import { Header } from '../layout/Header'
import { TopNotices } from '../layout/TopNotices'
import { ACTIVE_USER_STORAGE_KEY, useActiveUser } from '../../context/userContext'
import { FEATURE_NOTICE_TEXTS } from '../../context/notificationsContext'
import { getFakeApi } from '../../test/fakeApi'
import { TestProviders } from '../../test/TestProviders'

// The Quiet Town: sin reseñas en los fixtures
const MOVIE_ID = '64f000000000000000000002'
const MOVIE_TITLE = 'The Quiet Town'
// Blade Runner: usr_0001 (Alice Smith) ya la calificó con 5 estrellas
const RATED_MOVIE_ID = '64f000000000000000000001'

function renderReviewForm(props?: { movieId?: string; movieTitle?: string; withHeader?: boolean }) {
  return render(
    <TestProviders>
      <MemoryRouter>
        {props?.withHeader && <Header />}
        <TopNotices />
        <ReviewForm
          movieId={props?.movieId ?? MOVIE_ID}
          movieTitle={props?.movieTitle ?? MOVIE_TITLE}
        />
      </MemoryRouter>
    </TestProviders>,
  )
}

function SwitchUserButton({ id, displayName }: { id: string; displayName: string }) {
  const { setActiveUser } = useActiveUser()
  return (
    <button type="button" onClick={() => setActiveUser({ id, displayName })}>
      Cambiar a {displayName}
    </button>
  )
}

function seedActiveUser(id = 'usr_0005', displayName = 'Elena Paz') {
  window.localStorage.setItem(ACTIVE_USER_STORAGE_KEY, JSON.stringify({ id, displayName }))
}

beforeEach(() => {
  window.localStorage.clear()
})

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('ReviewForm', () => {
  it('prompts to choose an identity when no active user is selected and opens UserMenu', async () => {
    const user = userEvent.setup()
    renderReviewForm({ withHeader: true })

    expect(screen.getByText(/elegí un usuario para votar y comentar/i)).toBeInTheDocument()
    expect(getFakeApi().requestsTo('/api/interactions')).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: /^elegir usuario$/i }))

    expect(
      await screen.findByRole('dialog', { name: /selector de identidad de usuario/i }),
    ).toBeInTheDocument()
  })

  it('requires a rating between 1 and 5 before submitting', async () => {
    const user = userEvent.setup()
    seedActiveUser()

    renderReviewForm()

    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(
      screen.getByText(/elegí una calificación entre 1 y 5 estrellas antes de enviar/i),
    ).toBeInTheDocument()
    expect(getFakeApi().requestsTo('/api/interactions', 'POST')).toHaveLength(0)
  })

  it('submits rating and comment, shows a clear confirmation without "queued" wording and shows "Tu reseña"', async () => {
    const user = userEvent.setup()
    seedActiveUser('usr_0005', 'Elena Paz')

    renderReviewForm()

    // Sin reseña previa: no hay tarjeta "Tu reseña"
    await waitFor(() => {
      expect(getFakeApi().requestsTo('/api/interactions', 'GET')).toHaveLength(1)
    })
    expect(screen.queryByRole('heading', { name: 'Tu reseña' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: /4 estrellas/i }))
    await user.type(
      screen.getByLabelText(/comentario \(opcional\)/i),
      'Muy buen suspenso de principio a fin.',
    )
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(await screen.findByText('¡Listo! Tu reseña se envió correctamente.')).toBeInTheDocument()
    expect(screen.queryByText(/cola|encolad|queued/i)).not.toBeInTheDocument()

    const [post] = getFakeApi().requestsTo('/api/interactions', 'POST')
    expect(post.body).toEqual({
      movie_id: MOVIE_ID,
      user_id: 'usr_0005',
      rating: 4,
      comment: 'Muy buen suspenso de principio a fin.',
    })

    // La tarjeta "Tu reseña" refleja lo enviado y el formulario conserva los valores
    const ownReview = screen.getByRole('article', { name: 'Tu reseña' })
    expect(within(ownReview).getByText('4/5')).toBeInTheDocument()
    expect(within(ownReview).getByText('Muy buen suspenso de principio a fin.')).toBeInTheDocument()
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toHaveValue(
      'Muy buen suspenso de principio a fin.',
    )
  })

  it('shows "Tu reseña" with the existing vote, prefills the form and updates the card after resubmitting', async () => {
    const user = userEvent.setup()
    seedActiveUser('usr_0001', 'Alice Smith')

    renderReviewForm({ movieId: RATED_MOVIE_ID, movieTitle: 'Blade Runner' })

    const ownReview = await screen.findByRole('article', { name: 'Tu reseña' })
    expect(within(ownReview).getByText('5/5')).toBeInTheDocument()
    expect(within(ownReview).getByText(/una obra maestra visual y filosófica/i)).toBeInTheDocument()

    // Formulario precargado con la reseña existente
    await waitFor(() => {
      expect(screen.getByRole('radio', { name: /5 estrellas/i })).toHaveAttribute(
        'aria-checked',
        'true',
      )
    })
    const textarea = screen.getByLabelText(/comentario \(opcional\)/i)
    expect((textarea as HTMLTextAreaElement).value).toMatch(/una obra maestra visual y filosófica/i)

    await user.click(screen.getByRole('radio', { name: /3 estrellas/i }))
    await user.clear(textarea)
    await user.type(textarea, 'Al reverla me gustó menos.')
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(await screen.findByText('¡Listo! Tu reseña se envió correctamente.')).toBeInTheDocument()
    const updated = screen.getByRole('article', { name: 'Tu reseña' })
    expect(within(updated).getByText('3/5')).toBeInTheDocument()
    expect(within(updated).getByText('Al reverla me gustó menos.')).toBeInTheDocument()
  })

  it('disables the section and shows the interactions waiting notice when GET /api/interactions returns 423', async () => {
    seedActiveUser()
    getFakeApi().locked.interactions = true

    renderReviewForm()

    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.waiting),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toBeDisabled()
    expect(screen.getByText(/todavía no está habilitada/i)).toBeInTheDocument()
  })

  it('activates the waiting notice on POST 423, keeps the typed comment and stays disabled after the silent detector succeeds', async () => {
    const user = userEvent.setup()
    seedActiveUser()

    renderReviewForm()

    await waitFor(() => {
      expect(getFakeApi().requestsTo('/api/interactions', 'GET')).toHaveLength(1)
    })
    getFakeApi().locked.interactions = true

    await user.click(screen.getByRole('radio', { name: /5 estrellas/i }))
    await user.type(
      screen.getByLabelText(/comentario \(opcional\)/i),
      'Comentario que no debe perderse',
    )
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/no pudimos enviar tu reseña/i)
    expect(screen.getByText(FEATURE_NOTICE_TEXTS.interactions.waiting)).toBeInTheDocument()
    expect(screen.getByLabelText(/comentario \(opcional\)/i)).toHaveValue(
      'Comentario que no debe perderse',
    )

    // El backend se habilita: el detector silencioso muestra el aviso, pero la sección no se habilita sola
    getFakeApi().locked.interactions = false
    expect(
      await screen.findByText(FEATURE_NOTICE_TEXTS.interactions.available),
    ).toBeInTheDocument()
    expect(screen.queryByText(FEATURE_NOTICE_TEXTS.interactions.waiting)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /enviar reseña/i })).toBeDisabled()
  })

  it('discards the previous user\'s draft and confirmation and prefills the new user\'s review when switching users', async () => {
    const user = userEvent.setup()
    seedActiveUser('usr_0005', 'Elena Paz')

    render(
      <TestProviders>
        <MemoryRouter>
          <SwitchUserButton id="usr_0001" displayName="Alice Smith" />
          <ReviewForm movieId={RATED_MOVIE_ID} movieTitle="Blade Runner" />
        </MemoryRouter>
      </TestProviders>,
    )

    await waitFor(() => {
      expect(getFakeApi().requestsTo('/api/interactions', 'GET')).toHaveLength(1)
    })
    await user.click(screen.getByRole('radio', { name: /2 estrellas/i }))
    await user.type(screen.getByLabelText(/comentario \(opcional\)/i), 'Borrador de Elena')
    await user.click(screen.getByRole('button', { name: /enviar reseña/i }))
    expect(await screen.findByText('¡Listo! Tu reseña se envió correctamente.')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /cambiar a alice smith/i }))

    expect(screen.queryByText('¡Listo! Tu reseña se envió correctamente.')).not.toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('radio', { name: /5 estrellas/i })).toHaveAttribute(
        'aria-checked',
        'true',
      )
    })
    const textarea = screen.getByLabelText(/comentario \(opcional\)/i) as HTMLTextAreaElement
    expect(textarea.value).toMatch(/una obra maestra visual y filosófica/i)
  })
})
