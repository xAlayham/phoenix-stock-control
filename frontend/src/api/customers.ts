import { api } from './client'

export interface Customer {
  id: number
  code: number
  name: string
  address: string | null
  contact_person: string | null
  phone: string | null
  email: string | null
  is_active: boolean
  created_at: string
  updated_at: string
}

/** Optional fields may be "" to leave empty (or clear when editing); the API stores null. */
export interface CustomerInput {
  name: string
  address: string
  contact_person: string
  phone: string
  email: string
}

export const CUSTOMERS_PAGE_SIZE = 50

export const listCustomers = (params: { q?: string; includeInactive?: boolean; offset?: number }) =>
  api<Customer[]>('/customers', {
    query: {
      q: params.q,
      include_inactive: params.includeInactive || undefined,
      limit: CUSTOMERS_PAGE_SIZE,
      offset: params.offset || undefined,
    },
  })

export const getCustomer = (id: number) => api<Customer>(`/customers/${id}`)

/** Over the customer's confirmed delivery notes (drafts and cancelled ones don't count). */
export interface CustomerTotals {
  delivery_notes: number
  sales: string // SAR
  cost: string // what the delivered stock cost
  profit: string
  last_delivery_date: string | null
}

export const getCustomerTotals = (id: number) => api<CustomerTotals>(`/customers/${id}/totals`)

export const createCustomer = (input: CustomerInput) =>
  api<Customer>('/customers', { method: 'POST', body: input })

export const updateCustomer = (id: number, input: CustomerInput) =>
  api<Customer>(`/customers/${id}`, { method: 'PATCH', body: input })

export const setCustomerActive = (id: number, active: boolean) =>
  api<Customer>(`/customers/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' })
