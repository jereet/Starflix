import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { MovieRail } from './MovieRail'
import { FIXTURE_MOVIES } from '../../test/fixtures/catalog'
import { ApiRequestError } from '../../api/client'

const sampleMovies = FIXTURE_MOVIES.slice(0, 4)

describe('MovieRail', () => {
  it('renders loading skeleton state while pending', () => {
    render(
      <MemoryRouter>
        <MovieRail
          title="Recomendadas para vos"
          movies={[]}
          isPending
          isError={false}
        />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('status', { name: /cargando recomendadas para vos/i }),
    ).toBeInTheDocument()
  })

  it('renders empty state when empty, and hides completely when hideWhenEmpty is true', () => {
    const { rerender } = render(
      <MemoryRouter>
        <MovieRail
          title="Películas similares"
          movies={[]}
          isPending={false}
          isError={false}
          emptyTitle="Sin similares"
          emptyDescription="No hay títulos relacionados."
        />
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { name: /sin similares/i })).toBeInTheDocument()

    rerender(
      <MemoryRouter>
        <MovieRail
          title="Recomendadas para vos"
          movies={[]}
          isPending={false}
          isError={false}
          hideWhenEmpty
        />
      </MemoryRouter>,
    )

    expect(screen.queryByRole('heading', { name: /recomendadas para vos/i })).not.toBeInTheDocument()
  })

  it('renders disabled notice when disabled prop or 423/503 error is active', () => {
    const { rerender } = render(
      <MemoryRouter>
        <MovieRail
          title="Recomendadas para vos"
          movies={sampleMovies}
          isPending={false}
          isError={false}
          disabled
          disabledReason="Motor indexando el catálogo."
        />
      </MemoryRouter>,
    )

    expect(screen.getByText(/recomendaciones temporalmente deshabilitadas/i)).toBeInTheDocument()
    expect(screen.getByText(/motor indexando el catálogo/i)).toBeInTheDocument()
    expect(screen.queryByRole('link')).not.toBeInTheDocument()

    rerender(
      <MemoryRouter>
        <MovieRail
          title="Recomendadas para vos"
          movies={[]}
          isPending={false}
          isError
          error={new ApiRequestError(423, 'INDEXING', 'Indexación en curso')}
        />
      </MemoryRouter>,
    )

    expect(screen.getByText(/indexación en curso/i)).toBeInTheDocument()
  })

  it('supports keyboard navigation (ArrowRight, ArrowLeft, End, Home) across cards', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <MovieRail
          title="Recomendadas para vos"
          movies={sampleMovies}
          isPending={false}
          isError={false}
        />
      </MemoryRouter>,
    )

    const links = screen.getAllByRole('link')
    expect(links).toHaveLength(4)

    links[0].focus()
    expect(links[0]).toHaveFocus()

    await user.keyboard('{ArrowRight}')
    expect(links[1]).toHaveFocus()

    await user.keyboard('{ArrowLeft}')
    expect(links[0]).toHaveFocus()

    await user.keyboard('{End}')
    expect(links[3]).toHaveFocus()

    await user.keyboard('{Home}')
    expect(links[0]).toHaveFocus()
  })

  it('renders error alert and invokes onRetry for unexpected errors', async () => {
    const user = userEvent.setup()
    const onRetry = vi.fn()

    render(
      <MemoryRouter>
        <MovieRail
          title="Películas similares"
          movies={[]}
          isPending={false}
          isError
          error={new Error('Error de red inesperado')}
          onRetry={onRetry}
        />
      </MemoryRouter>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(/error de red inesperado/i)
    await user.click(screen.getByRole('button', { name: /reintentar/i }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })
})
