import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { businessTodayIso } from '../../format'
import { item, movement } from '../../test/fixtures'
import { apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const BEANS = item()
const HISTORY = [
  movement({ id: 3, entry_type: 'adjustment', quantity: '-15.000', value: '-80.2215000', note: 'Torn sack', balance_quantity: '1335.000' }),
  movement({ id: 2 }),
  movement({ id: 1, entry_type: 'opening', quantity: '850.000', occurred_on: '2026-09-08', balance_quantity: '850.000' }),
]

function page(items = HISTORY, next: number | null = null): [number, unknown] {
  return [200, { items, next_before_id: next }]
}

function rowOf(element: HTMLElement) {
  return element.closest('tr') as HTMLElement
}

describe('item page', () => {
  it('shows the item with its stock figures', async () => {
    mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })

    renderApp('/items/1')

    expect(await screen.findByRole('heading', { name: '1 · Fava beans' })).toBeInTheDocument()
    expect(screen.getByText('فول')).toBeInTheDocument()
    expect(screen.getByText('1,600 KG')).toBeInTheDocument()
    expect(screen.getByText('5.3641 SAR')).toBeInTheDocument()
    expect(screen.getByText('8,582.56 SAR')).toBeInTheDocument()
    expect(screen.getByText('200 KG')).toBeInTheDocument()
  })

  it('lists movements newest first with the balance after each', async () => {
    mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })

    renderApp('/items/1')

    const adjustment = rowOf(await screen.findByText('Torn sack'))
    expect(within(adjustment).getByText('Adjustment')).toBeInTheDocument()
    expect(within(adjustment).getByText('-15')).toBeInTheDocument()
    expect(within(adjustment).getByText('1,335 KG')).toBeInTheDocument()

    const opening = rowOf(screen.getByText('Opening stock', { selector: 'td' }))
    expect(within(opening).getByText('+850')).toBeInTheDocument()
    expect(within(opening).getByText('08 Sept 2026')).toBeInTheDocument()

    const rows = screen.getAllByRole('row').slice(1) // skip the header
    expect(rows.map((row) => within(row).getAllByRole('cell')[1].textContent)).toEqual([
      'Adjustment',
      'Receipt',
      'Opening stock',
    ])
  })

  it('loads older movements on request', async () => {
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': (call) =>
        call.query.before_id === '2' ? page([HISTORY[2]]) : page(HISTORY.slice(0, 2), 2),
    })
    renderApp('/items/1')
    await screen.findByText('Torn sack')
    expect(screen.queryByText('+850')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByText('+850')).toBeInTheDocument()
    expect(calls.at(-1)?.query).toEqual({ limit: '50', before_id: '2' })
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('offers opening stock only before the first movement', async () => {
    mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page([]) })

    renderApp('/items/1')

    expect(await screen.findByRole('button', { name: 'Opening stock' })).toBeInTheDocument()
    expect(screen.getByText('No movements yet. Record the opening stock to start.')).toBeInTheDocument()
  })

  it('hides opening stock once the item has movements', async () => {
    mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })

    renderApp('/items/1')

    await screen.findByText('Torn sack')
    expect(screen.queryByRole('button', { name: 'Opening stock' })).not.toBeInTheDocument()
  })

  it("can't move stock of an inactive item", async () => {
    mockApi({ 'GET /items/1': [200, { ...BEANS, is_active: false }], 'GET /items/1/movements': page() })

    renderApp('/items/1')

    expect(await screen.findByRole('button', { name: 'Receive stock' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Adjust stock' })).toBeDisabled()
    expect(screen.getByText(/This item is inactive/)).toBeInTheDocument()
  })

  it('says so when the item does not exist', async () => {
    mockApi({ 'GET /items/99': apiError(404, 'item_not_found'), 'GET /items/99/movements': page([]) })

    renderApp('/items/99')

    expect(await screen.findByText("This item doesn't exist.")).toBeInTheDocument()
  })

  it('is reached from the items list', async () => {
    mockApi({
      'GET /items': [200, [BEANS]],
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
    })
    const { router } = renderApp('/items')

    await userEvent.click(await screen.findByRole('link', { name: 'Fava beans' }))

    expect(await screen.findByRole('heading', { name: '1 · Fava beans' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/items/1')
  })
})

describe('recording stock', () => {
  async function open(action: string) {
    renderApp('/items/1')
    await userEvent.click(await screen.findByRole('button', { name: action }))
    return within(await screen.findByRole('dialog'))
  }

  it('receives stock and refreshes the page', async () => {
    let received = false
    const { calls } = mockApi({
      'GET /items/1': () => [200, received ? { ...BEANS, stock_quantity: '1700.000' } : BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/receipts': () => {
        received = true
        return [201, movement()]
      },
    })
    const form = await open('Receive stock')

    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '100')
    await userEvent.type(form.getByRole('textbox', { name: /Cost per unit/ }), '5.5')
    await userEvent.type(form.getByRole('textbox', { name: /Note/ }), 'Supplier: Al Noor')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('1,700 KG')).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      quantity: '100',
      unit_cost: '5.5',
      occurred_on: businessTodayIso(),
      note: 'Supplier: Al Noor',
    })
  })

  it('needs a quantity and a cost for a receipt', async () => {
    const { calls } = mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })
    const form = await open('Receive stock')

    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(form.getAllByText('Required')).toHaveLength(2)
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('removes stock as a negative adjustment, at the average cost', async () => {
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/adjustments': [201, movement()],
    })
    const form = await open('Adjust stock')

    expect(form.getByText('Available: 1,600 KG')).toBeInTheDocument()
    expect(form.queryByRole('textbox', { name: /Cost per unit/ })).not.toBeInTheDocument()
    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '15')
    await userEvent.type(form.getByRole('textbox', { name: /Reason/ }), 'Torn sack')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'POST')).toBe(true))
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      quantity: '-15',
      note: 'Torn sack',
      occurred_on: businessTodayIso(),
    })
  })

  it('adds stock with an optional cost', async () => {
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/adjustments': [201, movement()],
    })
    const form = await open('Adjust stock')

    await userEvent.click(form.getByText('Add stock'))
    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '8')
    await userEvent.type(form.getByRole('textbox', { name: /Cost per unit/ }), '7.4')
    await userEvent.type(form.getByRole('textbox', { name: /Reason/ }), 'Found a sack')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'POST')).toBe(true))
    expect(calls.find((call) => call.method === 'POST')?.body).toMatchObject({
      quantity: '8',
      unit_cost: '7.4',
    })
  })

  it('requires a reason for an adjustment', async () => {
    const { calls } = mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })
    const form = await open('Adjust stock')

    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '15')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(form.getByText('Required')).toBeInTheDocument()
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows "not enough stock" under the quantity', async () => {
    mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/adjustments': apiError(409, 'insufficient_stock'),
    })
    const form = await open('Adjust stock')

    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '9999')
    await userEvent.type(form.getByRole('textbox', { name: /Reason/ }), 'Count')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByText('Not enough stock')).toBeInTheDocument()
  })

  it('refuses Arabic-Indic digits in the quantity', async () => {
    mockApi({ 'GET /items/1': [200, BEANS], 'GET /items/1/movements': page() })
    const form = await open('Receive stock')
    const quantity = form.getByRole('textbox', { name: /Quantity/ })

    await userEvent.type(quantity, '١٠٠')

    expect(quantity).toHaveValue('')
  })

  it('marks a save with an idempotency key, reused when retrying in the same form', async () => {
    let attempts = 0
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/receipts': () => {
        attempts += 1
        if (attempts === 1) throw new TypeError('Failed to fetch') // the answer got lost
        return [201, movement()]
      },
    })
    const form = await open('Receive stock')
    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '100')
    await userEvent.type(form.getByRole('textbox', { name: /Cost per unit/ }), '5.5')

    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText("Can't reach the server. Is the backend running?")).toBeInTheDocument()
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(attempts).toBe(2))
    const keys = calls.filter((call) => call.method === 'POST').map((call) => call.headers['Idempotency-Key'])
    expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/)
    expect(keys[1]).toBe(keys[0])
  })

  it('uses a new key for each new form', async () => {
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page(),
      'POST /items/1/receipts': [201, movement()],
    })
    renderApp('/items/1')

    for (const quantity of ['10', '20']) {
      await userEvent.click(await screen.findByRole('button', { name: 'Receive stock' }))
      const form = within(await screen.findByRole('dialog'))
      await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), quantity)
      await userEvent.type(form.getByRole('textbox', { name: /Cost per unit/ }), '5')
      await userEvent.click(form.getByRole('button', { name: 'Save' }))
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    }

    const keys = calls.filter((call) => call.method === 'POST').map((call) => call.headers['Idempotency-Key'])
    expect(keys).toHaveLength(2)
    expect(keys[0]).not.toBe(keys[1])
  })

  it('records opening stock', async () => {
    const { calls } = mockApi({
      'GET /items/1': [200, BEANS],
      'GET /items/1/movements': page([]),
      'POST /items/1/opening-stock': [201, movement({ entry_type: 'opening' })],
    })
    const form = await open('Opening stock')

    await userEvent.type(form.getByRole('textbox', { name: /Quantity/ }), '850')
    await userEvent.type(form.getByRole('textbox', { name: /Cost per unit/ }), '5.2')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.path === '/items/1/opening-stock')).toBe(true))
  })
})
