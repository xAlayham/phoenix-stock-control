import { api } from './client'

// Decimals are strings, exactly as the API sends them (see format.ts).

export interface Unit {
  id: number
  code: string
  name_ar: string
  name_en: string
}

export interface Item {
  id: number
  code: number
  name_ar: string
  name_en: string
  unit: Unit
  min_stock_level: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface ItemWithStock extends Item {
  stock_quantity: string
  stock_value: string
  average_cost: string | null
  is_low_stock: boolean
}

export interface ItemInput {
  code: number
  name_ar: string
  name_en: string
  unit_id: number
  min_stock_level: string
}

export type ItemChanges = Partial<Omit<ItemInput, 'code'>>

export const listUnits = () => api<Unit[]>('/units')

export const listItems = (params: { q?: string; includeInactive?: boolean }) =>
  api<ItemWithStock[]>('/items', {
    query: { q: params.q, include_inactive: params.includeInactive || undefined },
  })

export const getItem = (id: number) => api<ItemWithStock>(`/items/${id}`)

export const createItem = (input: ItemInput) =>
  api<Item>('/items', { method: 'POST', body: input })

export const updateItem = (id: number, changes: ItemChanges) =>
  api<Item>(`/items/${id}`, { method: 'PATCH', body: changes })

export const setItemActive = (id: number, active: boolean) =>
  api<Item>(`/items/${id}/${active ? 'activate' : 'deactivate'}`, { method: 'POST' })
