import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { setLanguage } from '../../i18n'
import { noteSummary } from '../../test/fixtures'
import { mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const CONFIRMED = noteSummary()
const DRAFT = noteSummary({ id: 2, number: null, status: 'draft', po_number: 'PO-1002', total: '75.00' })
const CANCELLED = noteSummary({ id: 3, number: 2, status: 'cancelled', po_number: 'PO-1003' })

function page(items = [DRAFT, CANCELLED, CONFIRMED], next: number | null = null): [number, unknown] {
  return [200, { items, next_before_id: next }]
}

function rowOf(text: string) {
  return screen.getByText(text).closest('tr') as HTMLElement
}

describe('delivery notes list', () => {
  it('shows each note with its number, date, customer, PO, lines, total and status', async () => {
    mockApi({ 'GET /delivery-notes': page() })

    renderApp('/delivery-notes')

    await screen.findByText('PO-1001')
    const row = rowOf('PO-1001')
    for (const text of ['1', '07 Nov 2026', 'Al Noor Trading', '2', '1,365.00', 'Confirmed']) {
      expect(within(row).getByText(text)).toBeInTheDocument()
    }
  })

  it('shows "Draft" instead of a number until a note is confirmed', async () => {
    mockApi({ 'GET /delivery-notes': page() })

    renderApp('/delivery-notes')

    await screen.findByText('PO-1002')
    expect(within(rowOf('PO-1002')).getAllByText('Draft')).toHaveLength(2) // number column and badge
    expect(within(rowOf('PO-1003')).getByText('Cancelled')).toBeInTheDocument()
  })

  it('filters by status', async () => {
    const { calls } = mockApi({ 'GET /delivery-notes': page() })
    renderApp('/delivery-notes')
    await screen.findByText('PO-1001')

    await userEvent.click(screen.getByRole('radio', { name: 'Confirmed' }))
    await waitFor(() => expect(calls.at(-1)?.query).toEqual({ status: 'confirmed', limit: '50' }))

    await userEvent.click(screen.getByRole('radio', { name: 'All' }))
    await waitFor(() => expect(calls.at(-1)?.query).toEqual({ limit: '50' }))
  })

  it('loads older notes on request', async () => {
    const { calls } = mockApi({
      'GET /delivery-notes': (call) =>
        call.query.before_id === '2' ? page([CONFIRMED]) : page([DRAFT, CANCELLED], 2),
    })
    renderApp('/delivery-notes')
    await screen.findByText('PO-1002')
    expect(screen.queryByText('PO-1001')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByText('PO-1001')).toBeInTheDocument()
    expect(calls.at(-1)?.query).toEqual({ limit: '50', before_id: '2' })
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    mockApi({ 'GET /delivery-notes': page([]) })

    renderApp('/delivery-notes')

    expect(await screen.findByText('No delivery notes yet.')).toBeInTheDocument()
  })

  it('says when a filter matches nothing', async () => {
    mockApi({ 'GET /delivery-notes': (call) => page(call.query.status ? [] : [CONFIRMED]) })
    renderApp('/delivery-notes')
    await screen.findByText('PO-1001')

    await userEvent.click(screen.getByRole('radio', { name: 'Cancelled' }))

    expect(await screen.findByText('No delivery notes with this status.')).toBeInTheDocument()
  })

  it('in Arabic, translates statuses but keeps western digits', async () => {
    mockApi({ 'GET /delivery-notes': page([CONFIRMED]) })
    await setLanguage('ar')

    renderApp('/delivery-notes')

    await screen.findByText('PO-1001')
    const row = rowOf('PO-1001')
    expect(within(row).getByText('مؤكد')).toBeInTheDocument()
    expect(within(row).getByText('1,365.00')).toBeInTheDocument()
    expect(row.textContent).not.toMatch(/[٠-٩]/)
  })

  it('is reached from the side menu', async () => {
    mockApi({ 'GET /items': [200, []], 'GET /delivery-notes': page([CONFIRMED]) })
    const { router } = renderApp('/items')

    await userEvent.click(await screen.findByRole('link', { name: 'Delivery notes' }))

    expect(await screen.findByText('PO-1001')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/delivery-notes')
  })
})
