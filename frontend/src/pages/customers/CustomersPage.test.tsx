import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { isolate } from '../../bidi'
import { customer } from '../../test/fixtures'
import { apiError, mockApi } from '../../test/mockApi'
import { renderApp } from '../../test/render'

const AL_NOOR = customer()
const WAHA = customer({
  id: 2,
  code: 2,
  name: 'مؤسسة الواحة للتموين',
  address: null,
  contact_person: 'أبو خالد',
  phone: '0501112233',
  email: null,
})

function rowOf(element: HTMLElement) {
  return element.closest('tr') as HTMLElement
}

function many(count: number, start = 1) {
  return Array.from({ length: count }, (_, i) =>
    customer({ id: start + i, code: start + i, name: `Customer ${start + i}` }),
  )
}

describe('customers list', () => {
  it('shows each customer with their contact details', async () => {
    mockApi({ 'GET /customers': [200, [AL_NOOR, WAHA]] })

    renderApp('/customers')

    const row = rowOf(await screen.findByText('Al Noor Trading'))
    expect(within(row).getByText('Prince Turki St, Al Khobar')).toBeInTheDocument()
    expect(within(row).getByText('Ahmed')).toBeInTheDocument()
    expect(within(row).getByText('+966 55 444 7788')).toBeInTheDocument()
    expect(within(row).getByText('orders@alnoor.example')).toBeInTheDocument()
    expect(screen.getByText('مؤسسة الواحة للتموين')).toBeInTheDocument()
  })

  it('searches after typing stops', async () => {
    const { calls } = mockApi({ 'GET /customers': [200, [AL_NOOR]] })
    renderApp('/customers')
    await screen.findByText('Al Noor Trading')

    await userEvent.type(screen.getByRole('textbox', { name: 'Search' }), 'noor')

    await waitFor(() => expect(calls.at(-1)?.query).toEqual({ q: 'noor', limit: '50' }))
    expect(calls.filter((call) => call.query.q !== undefined)).toHaveLength(1)
  })

  it('can include inactive customers', async () => {
    const { calls } = mockApi({ 'GET /customers': [200, [AL_NOOR]] })
    renderApp('/customers')
    await screen.findByText('Al Noor Trading')

    await userEvent.click(screen.getByRole('switch', { name: 'Show inactive' }))

    await waitFor(() =>
      expect(calls.at(-1)?.query).toEqual({ include_inactive: 'true', limit: '50' }),
    )
  })

  it('loads more when a page is full', async () => {
    const { calls } = mockApi({
      'GET /customers': (call) => [200, call.query.offset === '50' ? many(3, 51) : many(50)],
    })
    renderApp('/customers')
    await screen.findByText('Customer 50')
    expect(screen.queryByText('Customer 51')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Load more' }))

    expect(await screen.findByText('Customer 53')).toBeInTheDocument()
    expect(calls.at(-1)?.query).toEqual({ limit: '50', offset: '50' })
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('has no "load more" when everything fits on one page', async () => {
    mockApi({ 'GET /customers': [200, [AL_NOOR, WAHA]] })

    renderApp('/customers')

    await screen.findByText('Al Noor Trading')
    expect(screen.queryByRole('button', { name: 'Load more' })).not.toBeInTheDocument()
  })

  it('shows an empty state', async () => {
    mockApi({ 'GET /customers': [200, []] })

    renderApp('/customers')

    expect(await screen.findByText('No customers yet. Add your first customer.')).toBeInTheDocument()
  })

  it('is reached from the side menu', async () => {
    mockApi({ 'GET /items': [200, []], 'GET /customers': [200, [AL_NOOR]] })
    renderApp('/items')

    await userEvent.click(await screen.findByRole('link', { name: 'Customers' }))

    expect(await screen.findByText('Al Noor Trading')).toBeInTheDocument()
  })
})

describe('creating a customer', () => {
  async function openForm() {
    renderApp('/customers')
    await userEvent.click(await screen.findByRole('button', { name: 'New customer' }))
    return within(await screen.findByRole('dialog'))
  }

  it('needs only a name, and sends empty optional fields as ""', async () => {
    let created = false
    const { calls } = mockApi({
      'GET /customers': () => [200, created ? [customer({ name: 'Walk-in' })] : []],
      'POST /customers': () => {
        created = true
        return [201, customer({ name: 'Walk-in' })]
      },
    })
    const form = await openForm()

    await userEvent.type(form.getByRole('textbox', { name: /^Name/ }), 'Walk-in')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(await screen.findByText('Walk-in')).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      name: 'Walk-in',
      address: '',
      contact_person: '',
      phone: '',
      email: '',
    })
  })

  it('requires a name before sending', async () => {
    const { calls } = mockApi({ 'GET /customers': [200, []] })
    const form = await openForm()

    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(form.getByText('Required')).toBeInTheDocument()
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('explains a bad phone number and email under their fields', async () => {
    mockApi({
      'GET /customers': [200, []],
      'POST /customers': apiError(422, 'validation_error', [
        { field: 'phone', code: 'string_pattern_mismatch', message: '...' },
        { field: 'email', code: 'value_error', message: '...' },
      ]),
    })
    const form = await openForm()

    await userEvent.type(form.getByRole('textbox', { name: /^Name/ }), 'Al Noor')
    await userEvent.type(form.getByRole('textbox', { name: /Phone/ }), 'call me')
    await userEvent.type(form.getByRole('textbox', { name: /Email/ }), 'nope')
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    expect(
      await form.findByText('Use digits, spaces and + - ( ) only, at least 5'),
    ).toBeInTheDocument()
    expect(form.getByText('Not a valid email address')).toBeInTheDocument()
  })
})

describe('editing a customer', () => {
  async function openEditForm() {
    renderApp('/customers')
    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Edit' }))
    return within(await screen.findByRole('dialog', { name: 'Edit customer 1' }))
  }

  it('fills in the current details', async () => {
    mockApi({ 'GET /customers': [200, [AL_NOOR]] })

    const form = await openEditForm()

    expect(form.getByRole('textbox', { name: /^Name/ })).toHaveValue('Al Noor Trading')
    expect(form.getByRole('textbox', { name: /Phone/ })).toHaveValue('+966 55 444 7788')
    expect(form.getByRole('textbox', { name: /Address/ })).toHaveValue('Prince Turki St, Al Khobar')
  })

  it('clears a field by emptying it', async () => {
    const { calls } = mockApi({
      'GET /customers': [200, [AL_NOOR]],
      'PATCH /customers/:id': [200, { ...AL_NOOR, phone: null }],
    })
    const form = await openEditForm()

    await userEvent.clear(form.getByRole('textbox', { name: /Phone/ }))
    await userEvent.click(form.getByRole('button', { name: 'Save' }))

    await waitFor(() => expect(calls.some((call) => call.method === 'PATCH')).toBe(true))
    const patch = calls.find((call) => call.method === 'PATCH')!
    expect(patch.path).toBe('/customers/1')
    expect(patch.body).toMatchObject({ name: 'Al Noor Trading', phone: '' })
  })
})

describe('deactivating a customer', () => {
  it('asks first, then deactivates', async () => {
    const { calls } = mockApi({
      'GET /customers': [200, [AL_NOOR]],
      'POST /customers/:id/deactivate': [200, { ...AL_NOOR, is_active: false }],
    })
    renderApp('/customers')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    const confirm = within(await screen.findByRole('dialog', { name: 'Deactivate customer 1?' }))
    expect(confirm.getByText(`${isolate('Al Noor Trading')} will be hidden`, { exact: false })).toBeInTheDocument()
    await userEvent.click(confirm.getByRole('button', { name: 'Deactivate' }))

    await waitFor(() =>
      expect(calls.some((call) => call.path === '/customers/1/deactivate')).toBe(true),
    )
    expect(await screen.findByText('Customer 1 deactivated')).toBeInTheDocument()
  })

  it('cancelling changes nothing', async () => {
    const { calls } = mockApi({ 'GET /customers': [200, [AL_NOOR]] })
    renderApp('/customers')

    await userEvent.click(await screen.findByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Deactivate' }))
    await userEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }))

    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('reactivates an inactive customer without asking', async () => {
    const { calls } = mockApi({
      'GET /customers': [200, [{ ...AL_NOOR, is_active: false }]],
      'POST /customers/:id/activate': [200, AL_NOOR],
    })
    renderApp('/customers')

    expect(within(rowOf(await screen.findByText('Al Noor Trading'))).getByText('Inactive')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Actions 1' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Activate' }))

    await waitFor(() =>
      expect(calls.some((call) => call.path === '/customers/1/activate')).toBe(true),
    )
  })
})
