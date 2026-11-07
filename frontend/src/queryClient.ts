import { QueryClient } from '@tanstack/react-query'

import { ApiError } from './api/client'

/**
 * Retry once, but only failures that might go away: network errors and server
 * errors (5xx). A 4xx such as "item not found" will give the same answer again.
 */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status < 500) return false
  return failureCount < 1
}

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, refetchOnWindowFocus: false },
    },
  })
}
