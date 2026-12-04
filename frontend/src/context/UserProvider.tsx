import type React from 'react'
import { useCallback, useMemo, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { isValidUserId, type User } from '../types/user'
import { ACTIVE_USER_STORAGE_KEY, UserContext } from './userContext'

function readStoredUser(): User | null {
  if (typeof window === 'undefined') return null
  try {
    const raw = window.localStorage.getItem(ACTIVE_USER_STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<User> | null
    if (
      !parsed ||
      typeof parsed.id !== 'string' ||
      !isValidUserId(parsed.id)
    ) {
      window.localStorage.removeItem(ACTIVE_USER_STORAGE_KEY)
      return null
    }
    return {
      id: parsed.id,
      displayName:
        typeof parsed.displayName === 'string' && parsed.displayName.trim()
          ? parsed.displayName.trim()
          : parsed.id,
    }
  } catch {
    try {
      window.localStorage.removeItem(ACTIVE_USER_STORAGE_KEY)
    } catch {
      // Ignore storage errors in restricted environments
    }
    return null
  }
}

function writeStoredUser(user: User | null): void {
  if (typeof window === 'undefined') return
  try {
    if (!user) {
      window.localStorage.removeItem(ACTIVE_USER_STORAGE_KEY)
    } else {
      window.localStorage.setItem(ACTIVE_USER_STORAGE_KEY, JSON.stringify(user))
    }
  } catch {
    // Ignore storage quota / privacy errors
  }
}

export interface UserProviderProps {
  children: React.ReactNode
}

export const UserProvider: React.FC<UserProviderProps> = ({ children }) => {
  const queryClient = useQueryClient()
  const [activeUser, setActiveUserState] = useState<User | null>(readStoredUser)
  const [isUserMenuOpen, setUserMenuOpen] = useState(false)

  const setActiveUser = useCallback(
    (nextUser: User | null) => {
      if (nextUser && !isValidUserId(nextUser.id)) {
        return
      }
      setActiveUserState(nextUser)
      writeStoredUser(nextUser)
      void queryClient.invalidateQueries({ queryKey: ['recommendations'] })
    },
    [queryClient],
  )

  const openUserMenu = useCallback(() => setUserMenuOpen(true), [])
  const closeUserMenu = useCallback(() => setUserMenuOpen(false), [])

  const value = useMemo(
    () => ({
      activeUser,
      setActiveUser,
      isUserMenuOpen,
      setUserMenuOpen,
      openUserMenu,
      closeUserMenu,
    }),
    [activeUser, setActiveUser, isUserMenuOpen, openUserMenu, closeUserMenu],
  )

  return <UserContext.Provider value={value}>{children}</UserContext.Provider>
}
