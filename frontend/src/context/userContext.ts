import { createContext, useContext } from 'react'
import type { User } from '../types/user'

export const ACTIVE_USER_STORAGE_KEY = 'starflix:active-user'

export interface UserContextValue {
  activeUser: User | null
  setActiveUser: (user: User | null) => void
  isUserMenuOpen: boolean
  setUserMenuOpen: (open: boolean) => void
  openUserMenu: () => void
  closeUserMenu: () => void
}

export const UserContext = createContext<UserContextValue | null>(null)

export function useActiveUser(): UserContextValue {
  const context = useContext(UserContext)
  if (!context) {
    throw new Error('useActiveUser debe utilizarse dentro de un UserProvider.')
  }
  return context
}
