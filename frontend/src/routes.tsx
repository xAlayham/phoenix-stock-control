import { Navigate, type RouteObject } from 'react-router'

import { LoginPage } from './auth/LoginPage'
import { RequireLogin } from './auth/RequireLogin'
import { ActivityPage } from './pages/activity/ActivityPage'
import { CustomerPage } from './pages/customers/CustomerPage'
import { CustomersPage } from './pages/customers/CustomersPage'
import { DeliveryNoteFormPage } from './pages/deliveryNotes/DeliveryNoteFormPage'
import { DeliveryNotePage } from './pages/deliveryNotes/DeliveryNotePage'
import { DeliveryNotesPage } from './pages/deliveryNotes/DeliveryNotesPage'
import { ItemPage } from './pages/items/ItemPage'
import { ItemsPage } from './pages/items/ItemsPage'
import { NotFound } from './pages/Placeholders'

export const routes: RouteObject[] = [
  { path: 'login', element: <LoginPage /> },
  {
    element: <RequireLogin />,
    children: [
      { index: true, element: <Navigate to="/items" replace /> },
      { path: 'items', element: <ItemsPage /> },
      { path: 'items/:itemId', element: <ItemPage /> },
      { path: 'delivery-notes', element: <DeliveryNotesPage /> },
      { path: 'delivery-notes/new', element: <DeliveryNoteFormPage /> },
      { path: 'delivery-notes/:noteId', element: <DeliveryNotePage /> },
      { path: 'delivery-notes/:noteId/edit', element: <DeliveryNoteFormPage /> },
      { path: 'customers', element: <CustomersPage /> },
      { path: 'customers/:customerId', element: <CustomerPage /> },
      { path: 'activity', element: <ActivityPage /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
