import { Navigate, type RouteObject } from 'react-router'

import { AppLayout } from './layout/AppLayout'
import { CustomersPage } from './pages/customers/CustomersPage'
import { DeliveryNotesPage } from './pages/deliveryNotes/DeliveryNotesPage'
import { ItemPage } from './pages/items/ItemPage'
import { ItemsPage } from './pages/items/ItemsPage'
import { NotFound } from './pages/Placeholders'

export const routes: RouteObject[] = [
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/items" replace /> },
      { path: 'items', element: <ItemsPage /> },
      { path: 'items/:itemId', element: <ItemPage /> },
      { path: 'delivery-notes', element: <DeliveryNotesPage /> },
      { path: 'customers', element: <CustomersPage /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
