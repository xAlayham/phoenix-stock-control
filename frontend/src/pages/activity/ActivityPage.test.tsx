import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { AuditEntry } from '../../api/audit'
import { setLanguage } from '../../i18n'
import { me } from '../../test/fixtures'
import { mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

function entry(overrides: Partial<AuditEntry> = {}): AuditEntry {
  return {
    id: 1,
    occurred_at: '2026-11-09T21:30:00Z', // 00:30 on 10 Nov in Riyadh
    actor: { id: 1, username: 'admin', display_name: 'Abu Khalid' },
    action: 'item.updated',
    entity_type: 'item',
    entity_id: 3,
    before: { name_en: 'Cumin' },
    after: { name_en: 'Cumin, brown' },
    ...overrides,
  }
}

const page = (items: AuditEntry[], next: number | null = null): [number, unknown] => [
  200,
  { items, next_before_id: next },
]

function rowOf(cell: string | HTMLElement) {
  const element = typeof cell === 'string' ? screen.getByText(cell) : cell
  return element.closest('tr') as HTMLElement
}

describe('activity log', () => {
  it('shows who did what, when, and what changed', async () => {
    mockApi({ 'GET /audit-log': page([entry()]) })

    renderApp('/activity')

    const row = rowOf(await screen.findByText('Edited an item'))
    expect(within(row).getByText('10 Nov 2026, 00:30')).toBeInTheDocument()
    expect(within(row).getByText('Abu Khalid')).toBeInTheDocument()
    expect(within(row).getByRole('link', { name: 'Item #3' })).toHaveAttribute('href', '/items/3')
    expect(within(row).getByText('name_en: Cumin → Cumin, brown')).toBeInTheDocument()
  })

  it('summarises new records and names failed logins', async () => {
    mockApi({
      'GET /audit-log': page([
        entry({
          id: 2,
          action: 'auth.login_failed',
          actor: null,
          entity_type: 'user',
          entity_id: null,
          before: null,
          after: { username: 'admin', reason: 'wrong_password' },
        }),
        entry({
          id: 1,
          action: 'delivery_note.created',
          entity_type: 'delivery_note',
          entity_id: 7,
          before: null,
          after: { po_number: 'PO-77', customer_id: 1, status: 'draft' },
        }),
      ]),
    })

    renderApp('/activity')

    const failed = rowOf(await screen.findByText('Failed login'))
    expect(within(failed).getByText('System (command line)')).toBeInTheDocument()
    expect(within(failed).getByText('username: admin')).toBeInTheDocument()
    expect(within(failed).getByText('reason: wrong_password')).toBeInTheDocument()
    const created = rowOf('Created a delivery note')
    expect(within(created).getByRole('link', { name: 'Delivery note #7' })).toBeInTheDocument()
    expect(within(created).getByText('po_number: PO-77')).toBeInTheDocument()
    expect(within(created).queryByText(/customer_id/)).not.toBeInTheDocument()
  })

  it('filters by kind of record', async () => {
    const { calls } = mockApi({ 'GET /audit-log': page([entry()]) })
    renderApp('/activity')
    await screen.findByText('Edited an item')

    await userEvent.click(screen.getByRole('combobox', { name: 'Show' }))
    await userEvent.click(await screen.findByRole('option', { name: 'Delivery note' }))

    const last = calls.filter((call) => call.path === '/audit-log').at(-1)
    expect(last?.query.entity_type).toBe('delivery_note')
  })

  it('loads older entries on request', async () => {
    const { calls } = mockApi({
      'GET /audit-log': (call) =>
        call.query.before_id === '2'
          ? page([entry({ id: 1, action: 'item.created', before: null, after: { code: 3 } })])
          : page([entry({ id: 2 })], 2),
    })
    renderApp('/activity')
    await screen.findByText('Edited an item')

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByText('Created an item')).toBeInTheDocument()
    expect(calls.some((call) => call.query.before_id === '2')).toBe(true)
  })

  it('is closed to users without permission', async () => {
    const { calls } = mockApi({ 'GET /auth/me': [200, me({ permissions: [] })] })

    renderApp('/activity')

    expect(await screen.findByText("You don't have permission to do this")).toBeInTheDocument()
    expect(calls.some((call) => call.path === '/audit-log')).toBe(false)
  })

  it('in Arabic, translates the action', async () => {
    mockApi({ 'GET /audit-log': page([entry()]) })
    await setLanguage('ar')

    renderApp('/activity')

    expect(await screen.findByText('عدّل صنفًا')).toBeInTheDocument()
  })
})
