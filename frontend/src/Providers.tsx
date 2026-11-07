import { DirectionProvider, MantineProvider, createTheme } from '@mantine/core'
import { Notifications } from '@mantine/notifications'
import { type QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'

const theme = createTheme({
  primaryColor: 'orange',
})

/** Everything the app needs around it. Tests use the same providers. */
export function Providers({
  children,
  queryClient,
  env = 'default',
}: {
  children: ReactNode
  queryClient: QueryClient
  env?: 'default' | 'test'
}) {
  return (
    <QueryClientProvider client={queryClient}>
      <DirectionProvider>
        <MantineProvider theme={theme} env={env}>
          <Notifications />
          {children}
        </MantineProvider>
      </DirectionProvider>
    </QueryClientProvider>
  )
}
