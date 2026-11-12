import { api } from './client'

export interface AuditEntry {
  id: number
  occurred_at: string
  actor: { id: number; username: string; display_name: string } | null // null: command line
  action: string // e.g. "delivery_note.confirmed"
  entity_type: string // e.g. "delivery_note"
  entity_id: number | null
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
}

export interface AuditPage {
  items: AuditEntry[]
  next_before_id: number | null
}

export const listAuditLog = (params: { entityType?: string; beforeId?: number }) =>
  api<AuditPage>('/audit-log', {
    query: { entity_type: params.entityType, before_id: params.beforeId, limit: 50 },
  })
