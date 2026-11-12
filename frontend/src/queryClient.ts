import { MutationCache, QueryCache, QueryClient } from '@tanstack/react-query'

import { ApiError } from './api/client'
import { ME_KEY } from './auth/useMe'

/**
 * Retry once, but only failures that might go away: network errors and server
 * errors (5xx). A 4xx such as "item not found" will give the same answer again.
 */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status < 500) return false
  return failureCount < 1
}

export function createQueryClient() {
  // Any request answered "not logged in" (the session expired, or the user was
  // deactivated) marks the user as logged out, which shows the login page.
  const onError = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      client.setQueryData(ME_KEY, null)
    }
  }
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: { retry: shouldRetry, refetchOnWindowFocus: false },
    },
  })
  return client
}
