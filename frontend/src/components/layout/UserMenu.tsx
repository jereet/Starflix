import type React from 'react'
import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Check, ChevronDown, LogOut, RotateCcw, Search, User as UserIcon, X } from 'lucide-react'
import { fetchUsers } from '../../api/users'
import { useActiveUser } from '../../context/userContext'
import type { User } from '../../types/user'

const SEARCH_DEBOUNCE_MS = 150

export const UserMenu: React.FC = () => {
  const {
    activeUser,
    setActiveUser,
    isUserMenuOpen,
    setUserMenuOpen,
    closeUserMenu,
  } = useActiveUser()

  const containerRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const searchInputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const menuId = useId()
  const listboxId = useId()
  const searchInputId = useId()

  const [searchInput, setSearchInput] = useState('')
  const [debouncedQuery, setDebouncedQuery] = useState('')
  const [highlightedIndex, setHighlightedIndex] = useState(0)

  // Debounce search query while menu is open
  useEffect(() => {
    if (!isUserMenuOpen) return
    const trimmed = searchInput.trim()
    const timer = window.setTimeout(() => {
      setDebouncedQuery(trimmed)
    }, SEARCH_DEBOUNCE_MS)
    return () => window.clearTimeout(timer)
  }, [searchInput, isUserMenuOpen])

  // Focus search input when menu opens
  useEffect(() => {
    if (!isUserMenuOpen) return
    searchInputRef.current?.focus()
  }, [isUserMenuOpen])

  const handleClose = useCallback(
    (restoreFocus = false) => {
      closeUserMenu()
      setSearchInput('')
      setDebouncedQuery('')
      setHighlightedIndex(0)
      if (restoreFocus) {
        triggerRef.current?.focus()
      }
    },
    [closeUserMenu],
  )

  // Close when clicking outside
  useEffect(() => {
    if (!isUserMenuOpen) return
    const handlePointerDown = (event: PointerEvent) => {
      if (
        containerRef.current &&
        event.target instanceof Node &&
        !containerRef.current.contains(event.target)
      ) {
        handleClose(false)
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    return () => document.removeEventListener('pointerdown', handlePointerDown)
  }, [isUserMenuOpen, handleClose])

  const usersQuery = useQuery({
    queryKey: ['users', debouncedQuery],
    queryFn: ({ signal }) => fetchUsers(debouncedQuery, signal),
    enabled: isUserMenuOpen,
    placeholderData: keepPreviousData,
  })

  const users = usersQuery.data?.items ?? []
  const totalUsers = usersQuery.data?.total ?? 0
  const safeHighlightIndex =
    users.length === 0 ? -1 : Math.min(highlightedIndex, users.length - 1)

  const handleSelectUser = (user: User) => {
    setActiveUser(user)
    handleClose(true)
  }

  const handleClearIdentity = () => {
    setActiveUser(null)
    handleClose(true)
  }

  const handleToggle = () => {
    if (isUserMenuOpen) {
      handleClose(false)
    } else {
      setSearchInput('')
      setDebouncedQuery('')
      setHighlightedIndex(0)
      setUserMenuOpen(true)
    }
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key === 'Escape') {
      event.preventDefault()
      handleClose(true)
      return
    }

    if (users.length === 0) return

    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setHighlightedIndex((prev) => (prev + 1) % users.length)
      return
    }

    if (event.key === 'ArrowUp') {
      event.preventDefault()
      setHighlightedIndex((prev) => (prev - 1 + users.length) % users.length)
      return
    }

    if (event.key === 'Home') {
      event.preventDefault()
      setHighlightedIndex(0)
      return
    }

    if (event.key === 'End') {
      event.preventDefault()
      setHighlightedIndex(users.length - 1)
      return
    }

    if (
      event.key === 'Enter' &&
      safeHighlightIndex >= 0 &&
      event.target === searchInputRef.current
    ) {
      event.preventDefault()
      handleSelectUser(users[safeHighlightIndex])
    }
  }

  // Keep highlighted option visible when navigating via keyboard
  useEffect(() => {
    if (!isUserMenuOpen || safeHighlightIndex < 0 || !listRef.current) return
    const optionEl = listRef.current.querySelector<HTMLElement>(
      `[data-option-index="${safeHighlightIndex}"]`,
    )
    if (optionEl && typeof optionEl.scrollIntoView === 'function') {
      optionEl.scrollIntoView({ block: 'nearest' })
    }
  }, [isUserMenuOpen, safeHighlightIndex])

  const activeDescendantId =
    safeHighlightIndex >= 0 ? `${listboxId}-option-${safeHighlightIndex}` : undefined

  return (
    <div ref={containerRef} className="relative">
      {/* Trigger button: 44px touch target wrapping compact pill */}
      <button
        ref={triggerRef}
        type="button"
        onClick={handleToggle}
        aria-haspopup="dialog"
        aria-expanded={isUserMenuOpen}
        aria-controls={menuId}
        aria-label={
          activeUser
            ? `Identidad activa: ${activeUser.id} (${activeUser.displayName}). Cambiar usuario`
            : 'Elegir identidad de usuario'
        }
        className="group inline-flex items-center min-h-11 py-1 focus:outline-none cursor-pointer"
      >
        <span
          className={`flex items-center gap-2.5 h-9 px-3 rounded-full bg-starflix-surface border text-xs font-medium text-starflix-text transition-colors group-focus-visible:ring-2 group-focus-visible:ring-starflix-accent ${
            isUserMenuOpen || activeUser
              ? 'border-starflix-accent/70 group-hover:border-starflix-accent'
              : 'border-starflix-border group-hover:border-starflix-accent'
          }`}
        >
          <span
            className={`w-6 h-6 rounded-full flex items-center justify-center text-starflix-text shrink-0 ${
              activeUser ? 'bg-starflix-accent/30' : 'bg-starflix-muted/30'
            }`}
            aria-hidden="true"
          >
            <UserIcon className="w-3.5 h-3.5" />
          </span>
          <span className="hidden sm:inline tabular-nums">
            {activeUser ? activeUser.id : 'Elegir usuario'}
          </span>
          <ChevronDown
            className={`w-3.5 h-3.5 text-starflix-muted transition-transform duration-200 motion-reduce:transition-none ${
              isUserMenuOpen ? 'rotate-180' : ''
            }`}
            aria-hidden="true"
          />
        </span>
      </button>

      {/* Dropdown Dialog */}
      {isUserMenuOpen && (
        <div
          id={menuId}
          role="dialog"
          aria-label="Selector de identidad de usuario"
          onKeyDown={handleKeyDown}
          className="fixed left-4 right-4 top-[4.5rem] sm:absolute sm:left-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-[21rem] rounded-xl bg-starflix-bg border border-starflix-border shadow-lg z-50 overflow-hidden"
        >
          {/* Current identity banner */}
          <div className="px-4 py-3 bg-starflix-surface border-b border-starflix-muted/20 flex items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="text-xs font-semibold uppercase tracking-wider text-starflix-text-secondary">
                Identidad activa
              </p>
              {activeUser ? (
                <p className="text-sm font-semibold text-starflix-text truncate">
                  {activeUser.displayName}{' '}
                  <span className="font-metadata text-xs text-starflix-accent tabular-nums">
                    ({activeUser.id})
                  </span>
                </p>
              ) : (
                <p className="text-xs text-starflix-text-secondary">
                  Elegí un perfil para votar y ver recomendaciones.
                </p>
              )}
            </div>

            {activeUser && (
              <button
                type="button"
                onClick={handleClearIdentity}
                aria-label="Quitar identidad activa"
                title="Quitar identidad activa"
                className="min-w-11 min-h-11 -mr-2 inline-flex items-center justify-center rounded-lg text-starflix-text-secondary hover:text-starflix-text hover:bg-starflix-muted/20 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent shrink-0"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
              </button>
            )}
          </div>

          {/* Search input */}
          <div className="p-3 border-b border-starflix-muted/20">
            <div className="relative">
              <label htmlFor={searchInputId} className="sr-only">
                Buscar usuario por identificador o nombre
              </label>
              <Search
                className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-starflix-muted pointer-events-none"
                aria-hidden="true"
              />
              <input
                ref={searchInputRef}
                id={searchInputId}
                type="search"
                role="combobox"
                aria-autocomplete="list"
                aria-expanded={isUserMenuOpen}
                aria-controls={listboxId}
                aria-activedescendant={activeDescendantId}
                value={searchInput}
                onChange={(event) => {
                  setSearchInput(event.target.value)
                  setHighlightedIndex(0)
                }}
                placeholder="Buscar por ID (ej. usr_0001) o nombre..."
                className="w-full h-10 pl-9 pr-9 rounded-lg bg-starflix-surface border border-starflix-border text-starflix-text placeholder:text-starflix-muted text-xs focus:outline-none focus:border-starflix-accent focus:ring-1 focus:ring-starflix-accent transition-colors"
              />
              {searchInput.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput('')
                    setDebouncedQuery('')
                    setHighlightedIndex(0)
                    searchInputRef.current?.focus()
                  }}
                  aria-label="Limpiar búsqueda de usuario"
                  className="absolute right-0 top-1/2 -translate-y-1/2 w-10 h-10 inline-flex items-center justify-center text-starflix-text-secondary hover:text-starflix-text rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
                >
                  <X className="w-3.5 h-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>

          {/* Options list */}
          <div
            ref={listRef}
            id={listboxId}
            role="listbox"
            aria-label="Usuarios disponibles"
            className="max-h-64 overflow-y-auto p-1.5 space-y-0.5"
          >
            {usersQuery.isPending ? (
              <div role="status" className="space-y-1.5 p-2">
                {[1, 2, 3, 4].map((item) => (
                  <div
                    key={item}
                    aria-hidden="true"
                    className="h-10 rounded-lg bg-starflix-surface animate-pulse motion-reduce:animate-none"
                  />
                ))}
                <span className="sr-only">Cargando usuarios…</span>
              </div>
            ) : usersQuery.isError ? (
              <div role="alert" className="p-4 text-center space-y-3">
                <p className="text-xs text-starflix-text-secondary">
                  {usersQuery.error instanceof Error
                    ? usersQuery.error.message
                    : 'No pudimos cargar la lista de usuarios.'}
                </p>
                <button
                  type="button"
                  onClick={() => {
                    void usersQuery.refetch()
                  }}
                  className="h-9 px-4 rounded-md bg-starflix-accent text-starflix-text text-xs font-semibold inline-flex items-center gap-1.5 hover:bg-starflix-accent/90 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent"
                >
                  <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>Reintentar</span>
                </button>
              </div>
            ) : users.length === 0 ? (
              <p className="p-4 text-center text-xs text-starflix-text-secondary">
                No encontramos usuarios que coincidan con “{searchInput.trim()}”.
              </p>
            ) : (
              users.map((user, index) => {
                const isSelected = activeUser?.id === user.id
                const isHighlighted = index === safeHighlightIndex
                return (
                  <button
                    key={user.id}
                    id={`${listboxId}-option-${index}`}
                    data-option-index={index}
                    type="button"
                    role="option"
                    aria-selected={isSelected}
                    onMouseEnter={() => setHighlightedIndex(index)}
                    onClick={() => handleSelectUser(user)}
                    className={`w-full min-h-11 px-3 py-2 rounded-lg text-left flex items-center justify-between gap-3 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-starflix-accent ${
                      isSelected
                        ? 'bg-starflix-accent/20 text-starflix-text'
                        : isHighlighted
                          ? 'bg-starflix-surface text-starflix-text'
                          : 'text-starflix-text-secondary hover:bg-starflix-surface hover:text-starflix-text'
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-starflix-text tabular-nums">
                        {user.id}
                      </p>
                      <p className="text-xs text-starflix-text-secondary truncate">
                        {user.displayName}
                      </p>
                    </div>
                    {isSelected && (
                      <Check
                        className="w-4 h-4 text-starflix-accent shrink-0"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                )
              })
            )}
          </div>

          {/* Footer metadata */}
          {!usersQuery.isPending && !usersQuery.isError && totalUsers > 0 && (
            <div className="px-3 py-2 border-t border-starflix-muted/20 bg-starflix-surface/60">
              <p className="font-metadata text-xs text-starflix-text-secondary tabular-nums">
                {users.length < totalUsers
                  ? `Mostrando ${users.length} de ${totalUsers} usuarios · Buscá para filtrar`
                  : `${totalUsers} ${totalUsers === 1 ? 'usuario' : 'usuarios'}`}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
