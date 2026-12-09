import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { Header } from './Header'
import { UserProvider } from '../../context/UserProvider'
import { ACTIVE_USER_STORAGE_KEY, useActiveUser } from '../../context/userContext'
import * as usersApi from '../../api/users'

const ActionConsumer = ({ onEmit }: { onEmit: (userId: string | null) => void }) => {
  const { activeUser } = useActiveUser()
  return (
    <button type="button" onClick={() => onEmit(activeUser?.id ?? null)}>
      Emitir acción de prueba
    </button>
  )
}

function renderHeaderWithProvider(onEmit: (userId: string | null) => void = () => {}) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <UserProvider>
        <MemoryRouter>
          <Header />
          <ActionConsumer onEmit={onEmit} />
        </MemoryRouter>
      </UserProvider>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  window.localStorage.clear()
})

afterEach(() => {
  vi.restoreAllMocks()
  window.localStorage.clear()
})

describe('UserMenu & UserProvider', () => {
  it('starts without an active identity when localStorage is empty', () => {
    renderHeaderWithProvider()

    expect(
      screen.getByRole('button', { name: /elegir identidad de usuario/i }),
    ).toBeInTheDocument()
    expect(screen.getByText('Elegir usuario')).toBeInTheDocument()
  })

  it('searches users by id, selects one, persists to localStorage and passes id to actions', async () => {
    const user = userEvent.setup()
    const onEmit = vi.fn()
    renderHeaderWithProvider(onEmit)

    await user.click(screen.getByRole('button', { name: /elegir identidad de usuario/i }))

    const searchInput = await screen.findByRole('combobox', {
      name: /buscar usuario por identificador o nombre/i,
    })
    expect(searchInput).toHaveFocus()

    await user.type(searchInput, 'usr_0150')

    // Debounce + búsqueda: margen holgado para no fallar con la suite corriendo en paralelo
    const option = await screen.findByRole('option', { name: /usr_0150/i }, { timeout: 3000 })
    await user.click(option)

    expect(screen.getByText('usr_0150')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    const stored = JSON.parse(window.localStorage.getItem(ACTIVE_USER_STORAGE_KEY) ?? 'null')
    expect(stored).toMatchObject({ id: 'usr_0150' })

    // Verify actions read the selected active identity
    await user.click(screen.getByRole('button', { name: /emitir acción de prueba/i }))
    expect(onEmit).toHaveBeenCalledWith('usr_0150')
  })

  it('persists active user across simulated page reloads', async () => {
    const user = userEvent.setup()
    const firstRender = renderHeaderWithProvider()

    await user.click(screen.getByRole('button', { name: /elegir identidad de usuario/i }))
    const option = await screen.findByRole('option', { name: /usr_0006/i })
    await user.click(option)

    expect(screen.getByText('usr_0006')).toBeInTheDocument()

    // Simulate full reload: unmount tree and mount a fresh provider reading localStorage
    firstRender.unmount()

    const onEmitAfterReload = vi.fn()
    renderHeaderWithProvider(onEmitAfterReload)

    expect(screen.getByText('usr_0006')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /emitir acción de prueba/i }))
    expect(onEmitAfterReload).toHaveBeenCalledWith('usr_0006')
  })

  it('supports full keyboard navigation (ArrowDown, ArrowUp, Enter, Escape)', async () => {
    const user = userEvent.setup()
    renderHeaderWithProvider()

    const trigger = screen.getByRole('button', { name: /elegir identidad de usuario/i })
    await user.click(trigger)

    await screen.findByRole('option', { name: /usr_0001/i })

    // Move down to usr_0002, then to usr_0003, then back up to usr_0002, and press Enter
    await user.keyboard('{ArrowDown}{ArrowDown}{ArrowUp}{Enter}')

    expect(screen.getByText('usr_0002')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    // Reopen and close with Escape -> restores focus to trigger button
    const activeTrigger = screen.getByRole('button', { name: /identidad activa: usr_0002/i })
    await user.click(activeTrigger)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(activeTrigger).toHaveFocus()
  })

  it('clears invalid or out-of-range user stored in localStorage', () => {
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_9999', displayName: 'Fake User' }),
    )

    renderHeaderWithProvider()

    expect(screen.getByText('Elegir usuario')).toBeInTheDocument()
    expect(window.localStorage.getItem(ACTIVE_USER_STORAGE_KEY)).toBeNull()
  })

  it('allows clearing the active user identity from the menu', async () => {
    const user = userEvent.setup()
    window.localStorage.setItem(
      ACTIVE_USER_STORAGE_KEY,
      JSON.stringify({ id: 'usr_0001', displayName: 'Alice Smith' }),
    )

    renderHeaderWithProvider()

    await user.click(screen.getByRole('button', { name: /identidad activa: usr_0001/i }))
    await user.click(screen.getByRole('button', { name: /quitar identidad activa/i }))

    expect(screen.getByText('Elegir usuario')).toBeInTheDocument()
    expect(window.localStorage.getItem(ACTIVE_USER_STORAGE_KEY)).toBeNull()
  })

  it('shows error state and retries when fetching users fails', async () => {
    const user = userEvent.setup()
    const spy = vi
      .spyOn(usersApi, 'fetchUsers')
      .mockRejectedValueOnce(new Error('No pudimos conectar con el catálogo'))

    renderHeaderWithProvider()

    await user.click(screen.getByRole('button', { name: /elegir identidad de usuario/i }))

    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText(/no pudimos conectar con el catálogo/i)).toBeInTheDocument()

    spy.mockRestore()
    await user.click(screen.getByRole('button', { name: /reintentar/i }))

    await waitFor(() => {
      expect(screen.getByRole('option', { name: /usr_0001/i })).toBeInTheDocument()
    })
  })
})
