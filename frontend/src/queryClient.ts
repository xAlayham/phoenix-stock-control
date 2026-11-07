import { QueryClient } from '@tanstack/react-query'

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      // A failed request is shown to the user rather than silently retried 3 times.
      queries: { retry: 1, refetchOnWindowFocus: false },
    },
  })
}
