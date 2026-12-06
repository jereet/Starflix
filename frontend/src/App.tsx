import { useState } from 'react'
import { RouterProvider } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ApiRequestError } from './api/client'
import { SystemStatusProvider } from './context/SystemStatusProvider'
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
              if (error instanceof ApiRequestError && error.status === 404) {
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
      <SystemStatusProvider>
        <UserProvider>
          <RouterProvider router={router} />
        </UserProvider>
      </SystemStatusProvider>
    </QueryClientProvider>
  )
}
