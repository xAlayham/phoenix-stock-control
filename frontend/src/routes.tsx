import { Navigate, type RouteObject } from 'react-router'

import { AppLayout } from './layout/AppLayout'
import { ItemsPage } from './pages/items/ItemsPage'
import { ComingSoon, NotFound } from './pages/Placeholders'

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/items" replace /> },
      { path: 'items', element: <ItemsPage /> },
      { path: 'customers', element: <ComingSoon titleKey="nav.customers" /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
