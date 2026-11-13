import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { setLanguage } from '../../i18n'
import { customer, noteSummary } from '../../test/fixtures'
import { type ApiCall, mockApi } from '../../test/mockApi'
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

    expect(await screen.findByText('No delivery notes match these filters.')).toBeInTheDocument()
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

describe('filtering the list', () => {
  const AL_NOOR = customer({ id: 4, code: 4 })
  const listCalls = (calls: ApiCall[]) =>
    calls.filter((call) => call.method === 'GET' && call.path === '/delivery-notes')
  const lastQuery = (calls: ApiCall[]) => listCalls(calls).at(-1)?.query

  function backend() {
    return mockApi({
      'GET /delivery-notes': page([CONFIRMED]),
      'GET /customers': (call: ApiCall) => [
        200,
        !call.query.q || 'al noor trading'.includes(call.query.q.toLowerCase()) ? [AL_NOOR] : [],
      ],
      'GET /customers/:id': [200, AL_NOOR],
    })
  }

  it('by delivery date, both ends included', async () => {
    const { calls } = backend()
    const { router } = renderApp('/delivery-notes')
    await screen.findByText('PO-1001')

    await userEvent.type(screen.getByLabelText('From'), '2026-11-01')
    await userEvent.type(screen.getByLabelText('To'), '2026-11-30')

    await waitFor(() =>
      expect(lastQuery(calls)).toMatchObject({ date_from: '2026-11-01', date_to: '2026-11-30' }),
    )
    expect(router.state.location.search).toBe('?from=2026-11-01&to=2026-11-30')
  })

  it("doesn't ask for a range that ends before it starts", async () => {
    const { calls } = backend()
    renderApp('/delivery-notes?from=2026-11-30&to=2026-11-01')

    expect(await screen.findByText('Before the start date')).toBeInTheDocument()
    expect(listCalls(calls)).toHaveLength(0)
  })

  it('by customer', async () => {
    const { calls } = backend()
    const { router } = renderApp('/delivery-notes')
    await screen.findByText('PO-1001')

    await userEvent.type(screen.getByRole('combobox', { name: 'Customer' }), 'noor')
    await userEvent.click(await screen.findByRole('option', { name: '4 · Al Noor Trading' }))

    await waitFor(() => expect(lastQuery(calls)).toMatchObject({ customer_id: '4' }))
    expect(router.state.location.search).toBe('?customer=4')
  })

  it('keeps the filters in the address, so they survive a reload or the back button', async () => {
    const { calls } = backend()
    renderApp('/delivery-notes?status=confirmed&customer=4&from=2026-11-01')

    // The customer's name is fetched by its id, so it shows a moment later.
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'Customer' })).toHaveValue('4 · Al Noor Trading'),
    )
    expect(screen.getByLabelText('From')).toHaveValue('2026-11-01')
    expect(screen.getByRole('radio', { name: 'Confirmed' })).toBeChecked()
    expect(lastQuery(calls)).toEqual({
      status: 'confirmed',
      customer_id: '4',
      date_from: '2026-11-01',
      limit: '50',
    })
  })

  it('clears them all at once', async () => {
    const { calls } = backend()
    const { router } = renderApp('/delivery-notes?status=draft&customer=4&to=2026-11-30')
    await screen.findByText('PO-1001')

    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))

    await waitFor(() => expect(lastQuery(calls)).toEqual({ limit: '50' }))
    expect(router.state.location.search).toBe('')
    expect(screen.queryByRole('button', { name: 'Clear filters' })).not.toBeInTheDocument()
  })

  it("links each note's customer to their page", async () => {
    backend()
    const { router } = renderApp('/delivery-notes')

    await userEvent.click(await screen.findByRole('link', { name: 'Al Noor Trading' }))

    expect(router.state.location.pathname).toBe('/customers/1')
  })
})
