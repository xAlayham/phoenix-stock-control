import { API_BASE, api } from './client'
import type { Unit } from './items'

export type DeliveryNoteStatus = 'draft' | 'confirmed' | 'cancelled'

export interface CustomerSummary {
  id: number
  code: number
  name: string
}

export interface DeliveryNoteSummary {
  id: number
  number: number | null // assigned when confirmed
  status: DeliveryNoteStatus
  customer: CustomerSummary
  customer_name: string // as printed: frozen at confirmation
  po_number: string
  delivery_date: string // YYYY-MM-DD
  line_count: number
  total: string // SAR
}

export interface DeliveryNotePage {
  items: DeliveryNoteSummary[]
  next_before_id: number | null
}

export interface DeliveryNoteLine {
  line_no: number
  item: { id: number; code: number; name_ar: string; name_en: string; unit: Unit }
  quantity: string
  unit_price: string
  line_total: string
  cost: string | null // once confirmed
  profit: string | null
}

export interface DeliveryNote {
  id: number
  number: number | null
  status: DeliveryNoteStatus
  customer: CustomerSummary
  customer_name: string
  confirmed_at: string | null
  cancelled_at: string | null
  cancellation_reason: string | null
  po_number: string
  delivery_date: string
  delivery_location: string | null
  lines: DeliveryNoteLine[]
  total: string
  total_cost: string | null
  profit: string | null
  created_at: string
  updated_at: string
}

export const DELIVERY_NOTES_PAGE_SIZE = 50

export interface DeliveryNoteFilters {
  status?: DeliveryNoteStatus
  customerId?: number
  dateFrom?: string // YYYY-MM-DD, included
  dateTo?: string // YYYY-MM-DD, included
}

export const listDeliveryNotes = (params: DeliveryNoteFilters & { beforeId?: number }) =>
  api<DeliveryNotePage>('/delivery-notes', {
    query: {
      status: params.status,
      customer_id: params.customerId,
      date_from: params.dateFrom,
      date_to: params.dateTo,
      limit: DELIVERY_NOTES_PAGE_SIZE,
      before_id: params.beforeId,
    },
  })

/** Lines as sent to the API: one item at most once, at most 8 lines. */
export interface LineInput {
  item_id: number
  quantity: string
  unit_price: string
}

/** Give the customer as an id (picked from the list) or a typed name (found or created). */
export interface DeliveryNoteInput {
  customer_id?: number
  customer_name?: string
  po_number: string
  delivery_date: string
  delivery_location: string // "" means: the customer's address (new) / clear it (edit)
  lines: LineInput[]
}

export interface LastPrice {
  item_id: number
  unit_price: string | null
  delivery_note_id: number | null
  delivery_note_number: number | null
  delivery_date: string | null
}

export const getDeliveryNote = (id: number) => api<DeliveryNote>(`/delivery-notes/${id}`)

export const createDeliveryNote = (input: DeliveryNoteInput, idempotencyKey: string) =>
  api<DeliveryNote>('/delivery-notes', { method: 'POST', body: input, idempotencyKey })

export const updateDeliveryNote = (id: number, input: DeliveryNoteInput) =>
  api<DeliveryNote>(`/delivery-notes/${id}`, { method: 'PATCH', body: input })

export const deleteDeliveryNote = (id: number) =>
  api<void>(`/delivery-notes/${id}`, { method: 'DELETE' })

export const getLastPrice = (customerId: number, itemId: number) =>
  api<LastPrice>(`/customers/${customerId}/last-price`, { query: { item_id: itemId } })

/** Deduct the stock and assign the next number. Reuse the key for retries. */
export const confirmDeliveryNote = (id: number, idempotencyKey: string) =>
  api<DeliveryNote>(`/delivery-notes/${id}/confirm`, { method: 'POST', idempotencyKey })

/** Return the stock at its original cost; the number stays used. */
export const cancelDeliveryNote = (id: number, reason: string, idempotencyKey: string) =>
  api<DeliveryNote>(`/delivery-notes/${id}/cancel`, {
    method: 'POST',
    body: { reason },
    idempotencyKey,
  })

/** One short line, from an insufficient_stock error's details. */
export interface Shortage {
  item_id: number
  item_code: number
  requested: string
  available: string
}

/** The printed note (PDF), for confirmed and cancelled notes. A plain link,
 * so the browser shows it with its own print and share buttons. */
export const deliveryNotePdfUrl = (id: number) => `${API_BASE}/delivery-notes/${id}/pdf`
