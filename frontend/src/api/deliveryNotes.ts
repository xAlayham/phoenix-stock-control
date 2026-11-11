import { api } from './client'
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

export const listDeliveryNotes = (params: {
  status?: DeliveryNoteStatus
  customerId?: number
  beforeId?: number
}) =>
  api<DeliveryNotePage>('/delivery-notes', {
    query: {
      status: params.status,
      customer_id: params.customerId,
      limit: DELIVERY_NOTES_PAGE_SIZE,
      before_id: params.beforeId,
    },
  })
