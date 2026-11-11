import { api } from './client'

export type EntryType = 'opening' | 'receipt' | 'adjustment' | 'delivery' | 'delivery_reversal'

export interface Movement {
  id: number
  item_id: number
  entry_type: EntryType
  quantity: string // signed: positive in, negative out
  unit_cost: string
  value: string
  occurred_on: string // YYYY-MM-DD
  recorded_at: string
  note: string | null
  balance_quantity: string
  balance_value: string
  balance_average_cost: string | null
}

export interface MovementPage {
  items: Movement[]
  next_before_id: number | null
}

export interface InboundInput {
  quantity: string
  unit_cost: string
  occurred_on?: string
  note?: string
}

export interface AdjustmentInput {
  quantity: string // signed
  note: string // the reason, required
  unit_cost?: string // only for stock in
  occurred_on?: string
}

export const MOVEMENTS_PAGE_SIZE = 50

export const listMovements = (itemId: number, beforeId?: number) =>
  api<MovementPage>(`/items/${itemId}/movements`, {
    query: { limit: MOVEMENTS_PAGE_SIZE, before_id: beforeId },
  })

// Stock movements take an idempotency key: a double tap or a retry after a lost
// connection must not record the same delivery of goods twice.

export const recordOpeningStock = (itemId: number, input: InboundInput, idempotencyKey: string) =>
  api<Movement>(`/items/${itemId}/opening-stock`, { method: 'POST', body: input, idempotencyKey })

export const recordReceipt = (itemId: number, input: InboundInput, idempotencyKey: string) =>
  api<Movement>(`/items/${itemId}/receipts`, { method: 'POST', body: input, idempotencyKey })

export const recordAdjustment = (itemId: number, input: AdjustmentInput, idempotencyKey: string) =>
  api<Movement>(`/items/${itemId}/adjustments`, { method: 'POST', body: input, idempotencyKey })
