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

export const createCustomer = (input: CustomerInput) =>
  api<Customer>('/customers', { method: 'POST', body: input })

export const updateCustomer = (id: number, input: CustomerInput) =>
  api<Customer>(`/customers/${id}`, { method: 'PATCH', body: input })

export const setCustomerActive = (id: number, active: boolean) =>
  api<Customer>(`/customers/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' })
