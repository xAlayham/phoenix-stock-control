import { Navigate, type RouteObject } from 'react-router'

import { AppLayout } from './layout/AppLayout'
import { ComingSoon, NotFound } from './pages/Placeholders'

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/items" replace /> },
      { path: 'items', element: <ComingSoon titleKey="nav.items" /> },
      { path: 'customers', element: <ComingSoon titleKey="nav.customers" /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
