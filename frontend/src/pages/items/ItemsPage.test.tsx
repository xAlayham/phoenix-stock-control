import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { isolate } from '../../bidi'
import { setLanguage } from '../../i18n'
import { item, UNITS } from '../../test/fixtures'
import { apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const BEANS = item()
const ANISE = item({
  id: 3,
  code: 3,
  name_ar: 'يانسون',
  name_en: 'Anise',
  min_stock_level: '40.000',
  stock_quantity: '35.000',
  average_cost: '15.7500',
  is_low_stock: true,
})

/** The table row containing an element, or the element with this text. */
function rowOf(target: HTMLElement | string) {
  const element = typeof target === 'string' ? screen.getByText(target) : target
  return element.closest('tr') as HTMLElement
}

describe('items list', () => {
  it('shows each item with its stock, minimum and average cost', async () => {
    mockApi({ 'GET /items': [200, [BEANS]] })

    renderApp('/items')

    const row = rowOf(await screen.findByText('Fava beans'))
    expect(within(row).getByText('فول')).toBeInTheDocument() // the other language, below
    expect(within(row).getByText('1,600 KG')).toBeInTheDocument()
    expect(within(row).getByText('200')).toBeInTheDocument()
    expect(within(row).getByText('5.3641')).toBeInTheDocument()
  })

  it('marks low stock items', async () => {
    mockApi({ 'GET /items': [200, [BEANS, ANISE]] })

    renderApp('/items')

    expect(within(rowOf(await screen.findByText('Anise'))).getByText('Low stock')).toBeInTheDocument()
    expect(within(rowOf('Fava beans')).queryByText('Low stock')).not.toBeInTheDocument()
  })

  it('shows "—" as the average cost when there is no stock', async () => {
    mockApi({ 'GET /items': [200, [item({ stock_quantity: '0.000', average_cost: null })]] })

    renderApp('/items')

    expect(within(rowOf(await screen.findByText('Fava beans'))).getByText('—')).toBeInTheDocument()
  })

  it('in Arabic, shows Arabic names first but keeps western digits', async () => {
    mockApi({ 'GET /items': [200, [BEANS]] })
    await setLanguage('ar')

    renderApp('/items')

    const row = rowOf(await screen.findByText('فول'))
    expect(within(row).getByText('1,600 KG')).toBeInTheDocument()
    expect(row.textContent).not.toMatch(/[٠-٩]/) // no Arabic-Indic digits
  })

  it('searches after typing stops', async () => {
    const { calls } = mockApi({ 'GET /items': [200, [BEANS]] })
    renderApp('/items')
    await screen.findByText('Fava beans')

    await userEvent.type(screen.getByRole('textbox', { name: 'Search' }), 'fava')

    await waitFor(() => expect(calls.at(-1)?.query).toEqual({ q: 'fava' }))
    // Debounced: not one request per letter
    expect(calls.filter((call) => call.query.q !== undefined)).toHaveLength(1)
  })

  it('can include inactive items', async () => {
    const { calls } = mockApi({ 'GET /items': [200, [BEANS]] })
    renderApp('/items')
    await screen.findByText('Fava beans')

    await userEvent.click(screen.getByRole('switch', { name: 'Show inactive' }))

    await waitFor(() => expect(calls.at(-1)?.query).toEqual({ include_inactive: 'true' }))
  })

  it('shows an empty state', async () => {
    mockApi({ 'GET /items': [200, []] })

    renderApp('/items')

    expect(await screen.findByText('No items yet. Add your first item.')).toBeInTheDocument()
  })

  it('explains when the backend is down, and can retry', async () => {
    let up = false
    mockApi({
      'GET /items': () => {
        if (!up) throw new TypeError('Failed to fetch')
        return [200, [BEANS]]
      },
    })
    renderApp('/items')

    expect(
      await screen.findByText("Can't reach the server. Is the backend running?", {}, { timeout: 3000 }),
    ).toBeInTheDocument()

    up = true
    await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('Fava beans')).toBeInTheDocument()
  })
})

describe('creating an item', () => {
  async function openNewItemForm() {
    renderApp('/items')
    await userEvent.click(await screen.findByRole('button', { name: 'New item' }))
    return screen.findByRole('dialog')
  }

  async function fillForm(dialog: HTMLElement) {
    const form = within(dialog)
    await userEvent.type(form.getByRole('textbox', { name: /^Code/ }), '13')
    await userEvent.type(form.getByRole('textbox', { name: /Name \(Arabic\)/ }), 'سمسم')
    await userEvent.type(form.getByRole('textbox', { name: /Name \(English\)/ }), 'Sesame')
    await userEvent.click(form.getByRole('combobox', { name: /^Unit/ }))
    await userEvent.click(await screen.findByRole('option', { name: /Kilogram/ }))
    const minimum = form.getByRole('textbox', { name: /Minimum stock/ })
    await userEvent.clear(minimum)
    await userEvent.type(minimum, '25.5')
  }

  it('sends the new item and refreshes the list', async () => {
    let created = false
    const { calls } = mockApi({
      'GET /units': [200, UNITS],
      'GET /items': () => [200, created ? [BEANS, item({ id: 13, code: 13, name_en: 'Sesame' })] : [BEANS]],
      'POST /items': () => {
        created = true
        return [201, item({ id: 13, code: 13 })]
      },
    })
    const dialog = await openNewItemForm()

    await fillForm(dialog)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Sesame')).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      code: 13,
      name_ar: 'سمسم',
      name_en: 'Sesame',
      unit_id: 1,
      min_stock_level: '25.5',
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('checks required fields before sending', async () => {
    const { calls } = mockApi({ 'GET /units': [200, UNITS], 'GET /items': [200, []] })
    const dialog = await openNewItemForm()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(within(dialog).getByText('Must be a whole number above 0')).toBeInTheDocument()
    expect(within(dialog).getAllByText('Required')).toHaveLength(3) // two names and the unit
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows a taken code under the code field', async () => {
    mockApi({
      'GET /units': [200, UNITS],
      'GET /items': [200, []],
      'POST /items': apiError(409, 'item_code_taken'),
    })
    const dialog = await openNewItemForm()

    await fillForm(dialog)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(
      await within(dialog).findByText('An item with this code already exists'),
    ).toBeInTheDocument()
    expect(screen.getByRole('dialog')).toBeInTheDocument() // stays open to fix it
  })

  it("shows the backend's field errors under the right fields", async () => {
    mockApi({
      'GET /units': [200, UNITS],
      'GET /items': [200, []],
      'POST /items': apiError(422, 'validation_error', [
        { field: 'min_stock_level', code: 'decimal_max_places', message: '...' },
      ]),
    })
    const dialog = await openNewItemForm()

    await fillForm(dialog)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    expect(await within(dialog).findByText('Too many decimal places')).toBeInTheDocument()
  })
})

describe('number fields', () => {
  it('refuse Arabic-Indic digits: only western digits are accepted', async () => {
    mockApi({ 'GET /units': [200, UNITS], 'GET /items': [200, []] })
    renderApp('/items')
    await userEvent.click(await screen.findByRole('button', { name: 'New item' }))
    const form = within(await screen.findByRole('dialog'))
    const minimum = form.getByRole('textbox', { name: /Minimum stock/ })
    await userEvent.clear(minimum)

    await userEvent.type(minimum, '٢٥')
    expect(minimum).toHaveValue('')

    await userEvent.type(minimum, '25')
    expect(minimum).toHaveValue('25')
  })
})

describe('editing an item', () => {
  async function openEditForm() {
    renderApp('/items')
    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    return screen.findByRole('dialog', { name: 'Edit item 1' })
  }

  it('fills in the current values and locks the code', async () => {
    mockApi({ 'GET /units': [200, UNITS], 'GET /items': [200, [BEANS]] })

    const dialog = await openEditForm()

    const form = within(dialog)
    expect(form.getByRole('textbox', { name: /^Code/ })).toBeDisabled()
    expect(form.getByRole('textbox', { name: /^Code/ })).toHaveValue('1')
    expect(form.getByRole('textbox', { name: /Name \(English\)/ })).toHaveValue('Fava beans')
    expect(form.getByRole('textbox', { name: /Minimum stock/ })).toHaveValue('200')
  })

  it('sends the changes without the code', async () => {
    const { calls } = mockApi({
      'GET /units': [200, UNITS],
      'GET /items': [200, [BEANS]],
      'PATCH /items/:id': [200, BEANS],
    })
    const dialog = await openEditForm()

    const name = within(dialog).getByRole('textbox', { name: /Name \(English\)/ })
    await userEvent.clear(name)
    await userEvent.type(name, 'Broad beans')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'PATCH')).toBe(true))
    const patch = calls.find((call) => call.method === 'PATCH')!
    expect(patch.path).toBe('/items/1')
    expect(patch.body).toEqual({
      name_ar: 'فول',
      name_en: 'Broad beans',
      unit_id: 1,
      min_stock_level: '200',
    })
  })
})

describe('deactivating an item', () => {
  it('deactivates from the row menu', async () => {
    const { calls } = mockApi({
      'GET /items': [200, [BEANS]],
      'POST /items/:id/deactivate': [200, { ...BEANS, is_active: false }],
    })
    renderApp('/items')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    const confirm = within(await screen.findByRole('dialog', { name: 'Deactivate item 1?' }))
    expect(confirm.getByText(`${isolate('Fava beans')} will be hidden`, { exact: false })).toBeInTheDocument()
    await userEvent.click(confirm.getByRole('button', { name: 'Deactivate' }))

    await waitFor(() =>
      expect(calls.some((call) => call.path === '/items/1/deactivate')).toBe(true),
    )
    expect(await screen.findByText('Item 1 deactivated')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('asks first, and cancelling changes nothing', async () => {
    const { calls } = mockApi({ 'GET /items': [200, [BEANS]] })
    renderApp('/items')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    const confirm = within(await screen.findByRole('dialog'))
    await userEvent.click(confirm.getByRole('button', { name: 'Cancel' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('reactivates without asking', async () => {
    const { calls } = mockApi({
      'GET /items': [200, [{ ...BEANS, is_active: false }]],
      'POST /items/:id/activate': [200, BEANS],
    })
    renderApp('/items')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Activate' }))

    await waitFor(() => expect(calls.some((call) => call.path === '/items/1/activate')).toBe(true))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('offers to reactivate an inactive item', async () => {
    mockApi({ 'GET /items': [200, [{ ...BEANS, is_active: false }]] })
    renderApp('/items')

    expect(within(rowOf(await screen.findByText('Fava beans'))).getByText('Inactive')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Actions 1' }))
    expect(await screen.findByRole('menuitem', { name: 'Activate' })).toBeInTheDocument()
  })
})
