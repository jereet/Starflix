import { useState } from 'react'
import { RouterProvider } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ApiRequestError } from './api/client'
import { NotificationsProvider } from './context/NotificationsProvider'
import { ToastProvider } from './context/ToastProvider'
import { UserProvider } from './context/UserProvider'
import { router } from './router'

export default function App() {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 1000 * 60 * 5,
            refetchOnWindowFocus: false,
            retry: (failureCount, error) => {
              // 404 es definitivo y 423 se maneja con avisos + detector silencioso
              if (
                error instanceof ApiRequestError &&
                (error.status === 404 || error.status === 423)
              ) {
                return false
              }
              return failureCount < 1
            },
          },
        },
      }),
  )

  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <NotificationsProvider>
          <UserProvider>
            <RouterProvider router={router} />
          </UserProvider>
        </NotificationsProvider>
      </ToastProvider>
    </QueryClientProvider>
  )
}
