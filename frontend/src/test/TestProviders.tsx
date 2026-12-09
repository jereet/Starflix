import type React from 'react'
import { useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { NotificationsProvider } from '../context/NotificationsProvider'
import { UserProvider } from '../context/UserProvider'
import { ToastProvider } from '../context/ToastProvider'

/** Espera corta del detector silencioso en tests (en lugar de `Retry-After` segundos). */
export const TEST_RETRY_DELAY_MS = 25

function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
}

export interface TestProvidersProps {
  children: React.ReactNode
  queryClient?: QueryClient
}

export const TestProviders: React.FC<TestProvidersProps> = ({ children, queryClient }) => {
  const [client] = useState(() => queryClient ?? createTestQueryClient())
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <NotificationsProvider retryDelayMs={() => TEST_RETRY_DELAY_MS}>
          <UserProvider>{children}</UserProvider>
        </NotificationsProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
