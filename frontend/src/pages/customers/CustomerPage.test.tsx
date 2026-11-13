import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { customer, me, noteSummary } from '../../test/fixtures'
import { type ApiCall, apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const AL_NOOR = customer({ id: 4, code: 4 })
const TOTALS = {
  delivery_notes: 2,
  sales: '12500.00',
  cost: '9800.50',
  profit: '2699.50',
  last_delivery_date: '2026-11-10', // not a date in NOTES, so it's found only once
}
const NOTES = [
  noteSummary({ id: 9, number: 2, po_number: 'PO-2002', delivery_date: '2026-11-08' }),
  noteSummary({ id: 8, number: null, status: 'draft', po_number: 'PO-2001' }),
]

function backend(overrides = {}) {
  return mockApi({
    'GET /customers/:id': [200, AL_NOOR],
    'GET /customers/:id/totals': [200, TOTALS],
    'GET /delivery-notes': [200, { items: NOTES, next_before_id: null }],
    ...overrides,
  })
}

const gets = (calls: ApiCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

describe('customer page', () => {
  it('shows the details, totals and delivery history', async () => {
    const { calls } = backend()
    renderApp('/customers/4')

    expect(await screen.findByRole('heading', { name: '4 · Al Noor Trading' })).toBeInTheDocument()
    for (const text of ['Ahmed', '+966 55 444 7788', 'orders@alnoor.example', 'Prince Turki St, Al Khobar']) {
      expect(screen.getByText(text)).toBeInTheDocument()
    }
    expect(await screen.findByText('12,500.00 SAR')).toBeInTheDocument()
    expect(screen.getByText('2,699.50 SAR')).toBeInTheDocument()
    expect(screen.getByText('10 Nov 2026')).toBeInTheDocument()

    expect(await screen.findByText('PO-2002')).toBeInTheDocument()
    expect(screen.getByText('PO-2001')).toBeInTheDocument()
    expect(screen.queryByRole('columnheader', { name: 'Customer' })).not.toBeInTheDocument()
    expect(gets(calls, '/delivery-notes')[0].query).toMatchObject({ customer_id: '4' })
  })

  it('links each note in the history to its page', async () => {
    backend()
    const { router } = renderApp('/customers/4')

    await userEvent.click(await screen.findByRole('link', { name: '2' }))

    expect(router.state.location.pathname).toBe('/delivery-notes/9')
  })

  it('says when there are no deliveries yet', async () => {
    backend({
      'GET /customers/:id/totals': [
        200,
        { ...TOTALS, delivery_notes: 0, sales: '0.00', cost: '0.00', profit: '0.00', last_delivery_date: null },
      ],
      'GET /delivery-notes': [200, { items: [], next_before_id: null }],
    })
    renderApp('/customers/4')

    expect(await screen.findByText('No delivery notes for this customer yet.')).toBeInTheDocument()
    expect(screen.getAllByText('0.00 SAR')).toHaveLength(2)
  })

  it('starts a new delivery note for this customer', async () => {
    backend()
    const { router } = renderApp('/customers/4')

    await userEvent.click(await screen.findByRole('link', { name: 'New delivery note' }))

    expect(router.state.location.pathname).toBe('/delivery-notes/new')
    expect(router.state.location.search).toBe('?customer=4')
  })

  it('offers no new delivery note for an inactive customer', async () => {
    backend({ 'GET /customers/:id': [200, { ...AL_NOOR, is_active: false }] })
    renderApp('/customers/4')

    expect(await screen.findByText('Inactive')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'New delivery note' })).not.toBeInTheDocument()
  })

  it('hides the buttons from someone who may not use them', async () => {
    backend({ 'GET /auth/me': [200, me({ permissions: [] })] })
    renderApp('/customers/4')

    await screen.findByRole('heading', { name: '4 · Al Noor Trading' })
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'New delivery note' })).not.toBeInTheDocument()
  })

  it('edits the customer and shows the change', async () => {
    let saved = AL_NOOR
    backend({
      'GET /customers/:id': () => [200, saved],
      'PATCH /customers/:id': (call: ApiCall) => {
        saved = { ...AL_NOOR, ...(call.body as object) }
        return [200, saved]
      },
    })
    renderApp('/customers/4')

    await userEvent.click(await screen.findByRole('button', { name: 'Edit' }))
    const dialog = within(await screen.findByRole('dialog'))
    await userEvent.clear(dialog.getByRole('textbox', { name: /^Phone/ }))
    await userEvent.type(dialog.getByRole('textbox', { name: /^Phone/ }), '013 864 1234')
    await userEvent.click(dialog.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('013 864 1234')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it("says so when the customer doesn't exist", async () => {
    backend({ 'GET /customers/:id': apiError(404, 'customer_not_found') })
    renderApp('/customers/99')

    expect(await screen.findByText("This customer doesn't exist.")).toBeInTheDocument()
  })
})

describe('customers list', () => {
  it("links each customer's name to their page", async () => {
    backend({ 'GET /customers': [200, [AL_NOOR]] })
    const { router } = renderApp('/customers')

    await userEvent.click(await screen.findByRole('link', { name: 'Al Noor Trading' }))

    expect(router.state.location.pathname).toBe('/customers/4')
  })
})
