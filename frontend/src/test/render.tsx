import { render } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router'

import { Providers } from '../Providers'
import { createQueryClient } from '../queryClient'
import { routes } from '../routes'

/** Render the whole app at `path`, with a fresh query cache per test. */
export function renderApp(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  const queryClient = createQueryClient()
  render(
    <Providers queryClient={queryClient} env="test">
      <RouterProvider router={router} />
    </Providers>,
  )
  return { router }
}
