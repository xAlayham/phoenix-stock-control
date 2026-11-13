import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { isolate } from '../../bidi'
import { setLanguage } from '../../i18n'
import { deliveryNote, me, noteLine, noteSummary } from '../../test/fixtures'
import { type ApiCall, apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const CUMIN_LINE = noteLine({
  line_no: 2,
  item: { id: 2, code: 7, name_ar: 'كمون', name_en: 'Cumin', unit: noteLine().item.unit },
  quantity: '20.000',
  unit_price: '16.0000',
  line_total: '320.00',
})
const DRAFT = deliveryNote({ lines: [noteLine(), CUMIN_LINE], total: '1370.00' })
const CONFIRMED = deliveryNote({
  number: 12,
  status: 'confirmed',
  confirmed_at: '2026-11-08T11:00:00Z',
  lines: [
    noteLine({ cost: '712.50', profit: '337.50' }),
    { ...CUMIN_LINE, cost: '280.00', profit: '40.00' },
  ],
  total: '1370.00',
  total_cost: '992.50',
  profit: '377.50',
})
const CANCELLED = {
  ...CONFIRMED,
  status: 'cancelled' as const,
  cancelled_at: '2026-11-09T21:30:00Z', // 00:30 on 10 Nov in Riyadh
  cancellation_reason: 'Customer refused the goods',
}

const posts = (calls: ApiCall[]) => calls.filter((call) => call.method === 'POST')

function rowOf(text: string) {
  return screen.getByText(text).closest('tr') as HTMLElement
}

describe('viewing a delivery note', () => {
  it('shows the details, lines and total of a draft', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, DRAFT] })

    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('heading', { name: 'Draft delivery note' })).toBeInTheDocument()
    expect(screen.getByText('Al Noor Trading')).toBeInTheDocument()
    expect(screen.getByText('PO-77')).toBeInTheDocument()
    expect(screen.getByText('08 Nov 2026')).toBeInTheDocument()
    expect(screen.getByText('Warehouse 4, Dammam')).toBeInTheDocument()
    const cumin = rowOf('Cumin')
    for (const text of ['7', '20 KG', '16.00', '320.00']) {
      expect(within(cumin).getByText(text)).toBeInTheDocument()
    }
    expect(screen.getByText('1,370.00 SAR')).toBeInTheDocument()
    expect(screen.queryByText('Profit')).not.toBeInTheDocument() // no costs on a draft
  })

  it('shows cost and profit once confirmed', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })

    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('heading', { name: 'Delivery note 12' })).toBeInTheDocument()
    const beans = rowOf('Fava beans')
    expect(within(beans).getByText('712.50')).toBeInTheDocument()
    expect(within(beans).getByText('337.50')).toBeInTheDocument()
    expect(screen.getByText('992.50 SAR')).toBeInTheDocument()
    expect(screen.getByText('377.50 SAR')).toBeInTheDocument()
  })

  it('shows when and why a note was cancelled, in Riyadh time', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CANCELLED] })

    renderApp('/delivery-notes/7')

    expect(
      await screen.findByText(`Cancelled on 10 Nov 2026: ${isolate('Customer refused the goods')}`),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Cancel delivery note|Confirm/ })).not.toBeInTheDocument()
  })

  it('offers only the actions that fit the status', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, DRAFT] })
    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('button', { name: 'Confirm delivery' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Edit' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel delivery note' })).not.toBeInTheDocument()
  })

  it('says so when the note does not exist', async () => {
    mockApi({ 'GET /delivery-notes/:id': apiError(404, 'delivery_note_not_found') })

    renderApp('/delivery-notes/999')

    expect(await screen.findByText("This delivery note doesn't exist.")).toBeInTheDocument()
  })

  it('is opened from the list', async () => {
    mockApi({
      'GET /delivery-notes': [200, { items: [noteSummary({ id: 7, number: 12 })], next_before_id: null }],
      'GET /delivery-notes/:id': [200, CONFIRMED],
    })
    const { router } = renderApp('/delivery-notes')

    await userEvent.click(await screen.findByRole('link', { name: '12' }))

    expect(await screen.findByRole('heading', { name: 'Delivery note 12' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/delivery-notes/7')
  })

  it('in Arabic, shows Arabic item names and western digits', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })
    await setLanguage('ar')

    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('heading', { name: 'سند التسليم 12' })).toBeInTheDocument()
    expect(within(rowOf('كمون')).getByText('320.00')).toBeInTheDocument()
  })
})

describe('confirming', () => {
  async function confirm() {
    await userEvent.click(await screen.findByRole('button', { name: 'Confirm delivery' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Confirm this delivery note?' }))
    await userEvent.click(dialog.getByRole('button', { name: 'Confirm delivery' }))
  }

  it('asks first, then confirms and shows the number', async () => {
    let confirmed = false
    const { calls } = mockApi({
      'GET /delivery-notes/:id': () => [200, confirmed ? CONFIRMED : DRAFT],
      'POST /delivery-notes/:id/confirm': () => {
        confirmed = true
        return [200, CONFIRMED]
      },
    })
    renderApp('/delivery-notes/7')

    await confirm()

    expect(await screen.findByRole('heading', { name: 'Delivery note 12' })).toBeInTheDocument()
    expect(screen.getByText('Delivery note 12 confirmed')).toBeInTheDocument()
    expect(posts(calls)[0].path).toBe('/delivery-notes/7/confirm')
    expect(posts(calls)[0].headers['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('changes nothing when the dialog is dismissed', async () => {
    const { calls } = mockApi({ 'GET /delivery-notes/:id': [200, DRAFT] })
    renderApp('/delivery-notes/7')

    await userEvent.click(await screen.findByRole('button', { name: 'Confirm delivery' }))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(posts(calls)).toHaveLength(0)
  })

  it('shows each short line when there is not enough stock', async () => {
    mockApi({
      'GET /delivery-notes/:id': [200, DRAFT],
      'POST /delivery-notes/:id/confirm': [
        409,
        {
          error: {
            code: 'insufficient_stock',
            message: '...',
            details: [{ item_id: 2, item_code: 7, requested: '20.000', available: '12.500' }],
          },
        },
      ],
    })
    renderApp('/delivery-notes/7')

    await confirm()

    expect(await screen.findByText('Not enough stock to confirm')).toBeInTheDocument()
    expect(
      within(rowOf('Cumin')).getByText('Short: 20 KG needed, 12.5 KG in stock'),
    ).toBeInTheDocument()
    expect(within(rowOf('Fava beans')).queryByText(/^Short/)).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Draft delivery note' })).toBeInTheDocument()
  })

  it('names the inactive items that block it', async () => {
    mockApi({
      'GET /delivery-notes/:id': [200, DRAFT],
      'POST /delivery-notes/:id/confirm': [
        409,
        { error: { code: 'item_inactive', message: '...', details: { item_codes: [7] } } },
      ],
    })
    renderApp('/delivery-notes/7')

    await confirm()

    expect(
      await screen.findByText('These items are inactive: 7. Activate them or remove them from the note.'),
    ).toBeInTheDocument()
  })

  it('retries with the same idempotency key', async () => {
    let attempts = 0
    const { calls } = mockApi({
      'GET /delivery-notes/:id': [200, DRAFT],
      'POST /delivery-notes/:id/confirm': () => {
        attempts += 1
        if (attempts === 1) throw new TypeError('Failed to fetch')
        return [200, CONFIRMED]
      },
    })
    renderApp('/delivery-notes/7')

    await confirm()
    await screen.findByText("Can't reach the server. Is the backend running?")
    await confirm()

    await waitFor(() => expect(attempts).toBe(2))
    const keys = posts(calls).map((call) => call.headers['Idempotency-Key'])
    expect(keys[1]).toBe(keys[0])
  })
})

describe('cancelling', () => {
  async function openCancel() {
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel delivery note' }))
    return within(await screen.findByRole('dialog', { name: 'Cancel delivery note 12?' }))
  }

  it('asks for a reason and cancels', async () => {
    let cancelled = false
    const { calls } = mockApi({
      'GET /delivery-notes/:id': () => [200, cancelled ? CANCELLED : CONFIRMED],
      'POST /delivery-notes/:id/cancel': () => {
        cancelled = true
        return [200, CANCELLED]
      },
    })
    renderApp('/delivery-notes/7')
    const dialog = await openCancel()

    await userEvent.type(dialog.getByRole('textbox', { name: /Reason/ }), '  Customer refused the goods ')
    await userEvent.click(dialog.getByRole('button', { name: 'Cancel delivery note' }))

    expect(await screen.findByText(isolate('Customer refused the goods'), { exact: false })).toBeInTheDocument()
    expect(posts(calls)[0].body).toEqual({ reason: 'Customer refused the goods' })
    expect(posts(calls)[0].headers['Idempotency-Key']).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('requires a reason', async () => {
    const { calls } = mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })
    renderApp('/delivery-notes/7')
    const dialog = await openCancel()

    await userEvent.click(dialog.getByRole('button', { name: 'Cancel delivery note' }))

    expect(dialog.getByText('Required')).toBeInTheDocument()
    expect(posts(calls)).toHaveLength(0)
  })

  it('"Keep it" closes without cancelling', async () => {
    const { calls } = mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })
    renderApp('/delivery-notes/7')
    const dialog = await openCancel()

    await userEvent.click(dialog.getByRole('button', { name: 'Keep it' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(posts(calls)).toHaveLength(0)
  })
})

describe('deleting a draft from its page', () => {
  it('asks, deletes, and returns to the list', async () => {
    const { calls } = mockApi({
      'GET /delivery-notes/:id': [200, DRAFT],
      'DELETE /delivery-notes/:id': [204, null],
      'GET /delivery-notes': [200, { items: [], next_before_id: null }],
    })
    const { router } = renderApp('/delivery-notes/7')

    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Delete this draft?' }))
    await userEvent.click(dialog.getByRole('button', { name: 'Delete' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/delivery-notes'))
    expect(calls.some((call) => call.method === 'DELETE')).toBe(true)
  })
})

describe('printing a delivery note', () => {
  it('links a confirmed note to its PDF, opening in a new tab', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })
    renderApp('/delivery-notes/7')

    const print = await screen.findByRole('link', { name: 'Print' })

    expect(print).toHaveAttribute('href', `/api/delivery-notes/${CONFIRMED.id}/pdf`)
    expect(print).toHaveAttribute('target', '_blank')
  })

  it('can reprint a cancelled note', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CANCELLED] })
    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('link', { name: 'Print' })).toBeInTheDocument()
  })

  it('has nothing to print for a draft', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, DRAFT] })
    renderApp('/delivery-notes/7')

    await screen.findByRole('heading', { name: 'Draft delivery note' })
    expect(screen.queryByRole('link', { name: 'Print' })).not.toBeInTheDocument()
  })

  it('is there for someone who may not change anything', async () => {
    mockApi({
      'GET /auth/me': [200, me({ permissions: [] })],
      'GET /delivery-notes/:id': [200, CONFIRMED],
    })
    renderApp('/delivery-notes/7')

    expect(await screen.findByRole('link', { name: 'Print' })).toBeInTheDocument()
  })
})

describe('a delivery note in Arabic', () => {
  it('keeps a PO number left-to-right without moving it away from its label', async () => {
    mockApi({ 'GET /delivery-notes/:id': [200, CONFIRMED] })
    await setLanguage('ar')
    renderApp('/delivery-notes/7')

    const po = await screen.findByText('PO-77')

    // The text reads left to right, but the line it sits on follows the page
    // (right-aligned in Arabic), like the label above it.
    expect(po).toHaveAttribute('dir', 'ltr')
    expect(po.tagName).toBe('SPAN')
    expect(po.parentElement).not.toHaveAttribute('dir')
  })
})
