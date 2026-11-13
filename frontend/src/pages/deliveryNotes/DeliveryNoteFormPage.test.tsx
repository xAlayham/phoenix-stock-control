import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import type { DeliveryNote } from '../../api/deliveryNotes'
import { isolate } from '../../bidi'
import { businessTodayIso } from '../../format'
import { customer, item, noteSummary } from '../../test/fixtures'
import { type ApiCall, apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const AL_NOOR = customer()
const BEANS = item({ id: 1, code: 1, name_en: 'Fava beans', stock_quantity: '1600.000' })
const CUMIN = item({ id: 2, code: 2, name_ar: 'كمون', name_en: 'Cumin', stock_quantity: '30.000' })

const NO_LAST_PRICE = {
  item_id: 0,
  unit_price: null,
  delivery_note_id: null,
  delivery_note_number: null,
  delivery_date: null,
}

/** A fake backend for the form; override any route per test. */
function backend(overrides = {}) {
  return mockApi({
    'GET /customers': (call: ApiCall) => [
      200,
      call.query.q && 'al noor trading'.includes(call.query.q.toLowerCase()) ? [AL_NOOR] : [],
    ],
    'GET /items': [200, [BEANS, CUMIN]],
    'GET /customers/:id/last-price': (call: ApiCall) =>
      call.query.item_id === '1'
        ? [200, { item_id: 1, unit_price: '7.5000', delivery_note_id: 9, delivery_note_number: 12, delivery_date: '2026-11-01' }]
        : [200, NO_LAST_PRICE],
    'POST /delivery-notes': [201, { id: 5 }],
    'GET /delivery-notes': [200, { items: [], next_before_id: null }],
    ...overrides,
  })
}

async function openNewForm() {
  const { router } = renderApp('/delivery-notes/new')
  await screen.findByRole('heading', { name: 'New delivery note' })
  return router
}

async function pickCustomer(query = 'noor', option = 'Al Noor Trading') {
  await userEvent.type(screen.getByRole('combobox', { name: /^Customer/ }), query)
  await userEvent.click(await screen.findByRole('option', { name: option }))
}

async function chooseItem(lineNo: number, option: RegExp) {
  const line = within(screen.getByTestId(`line-${lineNo}`))
  await userEvent.click(line.getByRole('combobox', { name: /^Item/ }))
  await userEvent.click(await screen.findByRole('option', { name: option }))
}

function field(lineNo: number, name: RegExp) {
  return within(screen.getByTestId(`line-${lineNo}`)).getByRole('textbox', { name })
}

const posts = (calls: ApiCall[]) => calls.filter((call) => call.method === 'POST')

describe('creating a delivery note', () => {
  it('picks a customer, pre-fills the last price, and saves a draft', async () => {
    const { calls } = backend({ 'GET /delivery-notes/:id': [200, { ...DRAFT, id: 5 }] })
    const router = await openNewForm()

    await pickCustomer()
    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1001')
    await chooseItem(1, /Fava beans/)
    await userEvent.type(field(1, /Quantity/), '10')

    expect(field(1, /Unit price/)).toHaveValue('7.5')
    expect(screen.getByText('Last price for this customer: 7.50 (note 12, 01 Nov 2026)')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(posts(calls)).toHaveLength(1))
    expect(posts(calls)[0].body).toEqual({
      customer_id: 1,
      po_number: 'PO-1001',
      delivery_date: businessTodayIso(),
      delivery_location: '',
      lines: [{ item_id: 1, quantity: '10', unit_price: '7.5' }],
    })
    expect(posts(calls)[0].headers['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/)
    // Saving opens the new note, where it can be confirmed
    expect(await screen.findByRole('heading', { name: 'Draft delivery note' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/delivery-notes/5')
    expect(screen.getByText('Draft saved')).toBeInTheDocument()
  })

  it('sends a typed name for a new customer, and says one will be created', async () => {
    const { calls } = backend()
    await openNewForm()

    await userEvent.type(screen.getByRole('combobox', { name: /^Customer/ }), 'Madina Market')
    expect(
      await screen.findByText(`A new customer named "${isolate('Madina Market')}" will be created.`),
    ).toBeInTheDocument()
    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1')
    await chooseItem(1, /Cumin/)
    await userEvent.type(field(1, /Quantity/), '2')
    await userEvent.type(field(1, /Unit price/), '16')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(posts(calls)).toHaveLength(1))
    expect(posts(calls)[0].body).toMatchObject({ customer_name: 'Madina Market' })
    expect(posts(calls)[0].body).not.toHaveProperty('customer_id')
  })

  it('changing the text after picking a customer sends the new text as a name', async () => {
    const { calls } = backend()
    await openNewForm()

    await pickCustomer()
    await userEvent.type(screen.getByRole('combobox', { name: /^Customer/ }), ' Group')
    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1')
    await chooseItem(1, /Cumin/)
    await userEvent.type(field(1, /Quantity/), '1')
    await userEvent.type(field(1, /Unit price/), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(posts(calls)).toHaveLength(1))
    expect(posts(calls)[0].body).toMatchObject({ customer_name: 'Al Noor Trading Group' })
    expect(posts(calls)[0].body).not.toHaveProperty('customer_id')
  })

  it("doesn't overwrite a price that was already typed", async () => {
    backend()
    await openNewForm()

    await chooseItem(1, /Fava beans/)
    await userEvent.type(field(1, /Unit price/), '9')
    await pickCustomer()

    await screen.findByText(/Last price for this customer/)
    expect(field(1, /Unit price/)).toHaveValue('9')
  })

  it('keeps the price empty when the customer never bought the item', async () => {
    backend()
    await openNewForm()

    await pickCustomer()
    await chooseItem(1, /Cumin/)

    expect(field(1, /Unit price/)).toHaveValue('')
    expect(screen.queryByText(/Last price for this customer/)).not.toBeInTheDocument()
  })

  it('checks the required fields before sending', async () => {
    const { calls } = backend()
    await openNewForm()

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    // customer, PO number, and the line's item, quantity and price
    expect(screen.getAllByText('Required')).toHaveLength(5)
    expect(posts(calls)).toHaveLength(0)
  })

  it('shows the running total', async () => {
    backend()
    await openNewForm()

    await chooseItem(1, /Fava beans/)
    await userEvent.type(field(1, /Quantity/), '10')
    await userEvent.type(field(1, /Unit price/), '7.5')
    await userEvent.click(screen.getByRole('button', { name: 'Add item' }))
    await chooseItem(2, /Cumin/)
    await userEvent.type(field(2, /Quantity/), '2')
    await userEvent.type(field(2, /Unit price/), '16')

    expect(screen.getByText('Total: 107.00 SAR')).toBeInTheDocument()
  })

  it('offers each item only once', async () => {
    backend()
    await openNewForm()

    await chooseItem(1, /Fava beans/)
    await userEvent.click(screen.getByRole('button', { name: 'Add item' }))
    await userEvent.click(within(screen.getByTestId('line-2')).getByRole('combobox', { name: /^Item/ }))

    expect(await screen.findByRole('option', { name: /Cumin/ })).toBeInTheDocument()
    expect(screen.queryByRole('option', { name: /Fava beans/ })).not.toBeInTheDocument()
  })

  it('allows up to 8 items', async () => {
    backend()
    await openNewForm()
    const add = screen.getByRole('button', { name: 'Add item' })

    for (let i = 0; i < 7; i++) await userEvent.click(add)

    expect(screen.getAllByTestId(/^line-/)).toHaveLength(8)
    expect(add).toBeDisabled()
    expect(screen.getByText('A delivery note can have up to 8 items.')).toBeInTheDocument()
  })

  it('removes a line', async () => {
    backend()
    await openNewForm()
    await userEvent.click(screen.getByRole('button', { name: 'Add item' }))

    await userEvent.click(screen.getByRole('button', { name: 'Remove item 1' }))

    expect(screen.getAllByTestId(/^line-/)).toHaveLength(1)
  })

  it('warns, without blocking, when a quantity is more than the stock', async () => {
    backend()
    await openNewForm()

    await chooseItem(1, /Cumin/)
    expect(screen.getByText('In stock: 30 KG')).toBeInTheDocument()
    await userEvent.type(field(1, /Quantity/), '31')

    expect(
      screen.getByText('Only 30 KG in stock: confirming will fail unless more arrives.'),
    ).toBeInTheDocument()
  })

  it('shows "pick one" under the customer when the name is ambiguous', async () => {
    backend({ 'POST /delivery-notes': apiError(409, 'customer_ambiguous') })
    await openNewForm()

    await userEvent.type(screen.getByRole('combobox', { name: /^Customer/ }), 'Al Noor')
    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1')
    await chooseItem(1, /Cumin/)
    await userEvent.type(field(1, /Quantity/), '1')
    await userEvent.type(field(1, /Unit price/), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await screen.findByText('Several customers have this name: pick one from the list'),
    ).toBeInTheDocument()
  })

  it("shows the backend's line errors under the right field", async () => {
    backend({
      'POST /delivery-notes': apiError(422, 'validation_error', [
        { field: 'lines.0.quantity', code: 'decimal_max_places', message: '...' },
      ]),
    })
    await openNewForm()

    await pickCustomer()
    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1')
    await chooseItem(1, /Cumin/)
    await userEvent.type(field(1, /Quantity/), '1')
    await userEvent.type(field(1, /Unit price/), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(
      await within(screen.getByTestId('line-1')).findByText('Too many decimal places'),
    ).toBeInTheDocument()
  })

  it('labels two customers with the same name by their code', async () => {
    backend({
      'GET /customers': [
        200,
        [customer({ id: 1, code: 3, name: 'Al Noor' }), customer({ id: 2, code: 8, name: 'Al Noor' })],
      ],
    })
    await openNewForm()

    await userEvent.type(screen.getByRole('combobox', { name: /^Customer/ }), 'al')

    expect(await screen.findByRole('option', { name: 'Al Noor (3)' })).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Al Noor (8)' })).toBeInTheDocument()
  })
})

const DRAFT: DeliveryNote = {
  id: 7,
  number: null,
  status: 'draft',
  customer: { id: 1, code: 1, name: 'Al Noor Trading' },
  customer_name: 'Al Noor Trading',
  confirmed_at: null,
  cancelled_at: null,
  cancellation_reason: null,
  po_number: 'PO-77',
  delivery_date: '2026-11-08',
  delivery_location: 'Warehouse 4, Dammam',
  lines: [
    {
      line_no: 1,
      item: { id: 2, code: 2, name_ar: 'كمون', name_en: 'Cumin', unit: CUMIN.unit },
      quantity: '2.500',
      unit_price: '16.0000',
      line_total: '40.00',
      cost: null,
      profit: null,
    },
  ],
  total: '40.00',
  total_cost: null,
  profit: null,
  created_at: '2026-11-08T10:00:00Z',
  updated_at: '2026-11-08T10:00:00Z',
}

describe('editing a draft', () => {
  it('fills in the draft and saves the changes', async () => {
    const { calls } = backend({
      'GET /delivery-notes/:id': [200, DRAFT],
      'PATCH /delivery-notes/:id': [200, DRAFT],
    })
    renderApp('/delivery-notes/7/edit')

    expect(await screen.findByRole('heading', { name: 'Edit draft' })).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: /^Customer/ })).toHaveValue('Al Noor Trading')
    expect(screen.getByRole('textbox', { name: /PO number/ })).toHaveValue('PO-77')
    expect(field(1, /Quantity/)).toHaveValue('2.5')

    const po = screen.getByRole('textbox', { name: /PO number/ })
    await userEvent.clear(po)
    await userEvent.type(po, 'PO-78')
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'PATCH')).toBe(true))
    const patch = calls.find((call) => call.method === 'PATCH') as ApiCall
    expect(patch.path).toBe('/delivery-notes/7')
    expect(patch.body).toEqual({
      customer_id: 1,
      po_number: 'PO-78',
      delivery_date: '2026-11-08',
      delivery_location: 'Warehouse 4, Dammam',
      lines: [{ item_id: 2, quantity: '2.5', unit_price: '16' }],
    })
  })

  it("explains that a confirmed note can't be edited", async () => {
    backend({ 'GET /delivery-notes/:id': [200, { ...DRAFT, status: 'confirmed', number: 3 }] })

    renderApp('/delivery-notes/7/edit')

    expect(
      await screen.findByText('Only drafts can be edited. This note is Confirmed.'),
    ).toBeInTheDocument()
  })
})

describe('from the delivery notes list', () => {
  const DRAFT_ROW = noteSummary({ id: 7, number: null, status: 'draft', po_number: 'PO-77' })

  it('opens the new note form', async () => {
    backend({ 'GET /delivery-notes': [200, { items: [], next_before_id: null }] })
    const { router } = renderApp('/delivery-notes')

    await userEvent.click(await screen.findByRole('link', { name: 'New delivery note' }))

    expect(await screen.findByRole('heading', { name: 'New delivery note' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/delivery-notes/new')
  })

  it('edits a draft from its menu', async () => {
    backend({
      'GET /delivery-notes': [200, { items: [DRAFT_ROW], next_before_id: null }],
      'GET /delivery-notes/:id': [200, DRAFT],
    })
    const { router } = renderApp('/delivery-notes')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions PO-77' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Edit' }))

    expect(await screen.findByRole('heading', { name: 'Edit draft' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/delivery-notes/7/edit')
  })

  it('deletes a draft after asking', async () => {
    const { calls } = backend({
      'GET /delivery-notes': [200, { items: [DRAFT_ROW], next_before_id: null }],
      'DELETE /delivery-notes/:id': [204, null],
    })
    renderApp('/delivery-notes')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions PO-77' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Delete' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Delete this draft?' }))
    await userEvent.click(dialog.getByRole('button', { name: 'Delete' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'DELETE')).toBe(true))
    expect(await screen.findByText('Draft deleted')).toBeInTheDocument()
  })

  it('has no actions on confirmed notes', async () => {
    backend({ 'GET /delivery-notes': [200, { items: [noteSummary()], next_before_id: null }] })
    renderApp('/delivery-notes')

    await screen.findByText('PO-1001')

    expect(screen.queryByRole('button', { name: /^Actions/ })).not.toBeInTheDocument()
  })
})

describe('starting a delivery note from a customer', () => {
  it('starts with that customer picked', async () => {
    const { calls } = backend({ 'GET /customers/:id': [200, AL_NOOR] })
    renderApp(`/delivery-notes/new?customer=${AL_NOOR.id}`)
    await screen.findByRole('heading', { name: 'New delivery note' })

    expect(screen.getByRole('combobox', { name: /^Customer/ })).toHaveValue('Al Noor Trading')

    await userEvent.type(screen.getByRole('textbox', { name: /PO number/ }), 'PO-1001')
    await chooseItem(1, /Fava beans/)
    await userEvent.type(field(1, /Quantity/), '10')
    expect(field(1, /Unit price/)).toHaveValue('7.5') // the last price works: they're picked
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(posts(calls)).toHaveLength(1))
    expect(posts(calls)[0].body).toMatchObject({ customer_id: AL_NOOR.id })
    expect(posts(calls)[0].body).not.toHaveProperty('customer_name')
  })

  it('starts empty for an inactive customer, who can no longer be picked', async () => {
    backend({ 'GET /customers/:id': [200, customer({ is_active: false })] })
    renderApp('/delivery-notes/new?customer=1')
    await screen.findByRole('heading', { name: 'New delivery note' })

    expect(screen.getByRole('combobox', { name: /^Customer/ })).toHaveValue('')
  })
})
