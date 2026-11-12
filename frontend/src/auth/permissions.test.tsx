import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import {
  customer,
  deliveryNote,
  item,
  me,
  noteSummary,
} from '../test/fixtures'
import { mockApi } from '../test/mockApi'
import { renderApp } from '../test/render'

const READ_ONLY = me({ display_name: 'Viewer', role: 'viewer', permissions: [] })
const CLERK = me({
  display_name: 'Clerk',
  role: 'clerk',
  permissions: ['delivery_notes.edit', 'delivery_notes.confirm'],
})
const page = (items: unknown[]) => [200, { items, next_before_id: null }] as [number, unknown]

describe('buttons a user may not use are hidden', () => {
  it('items: no new, edit, receive or adjust for a read-only user', async () => {
    mockApi({
      'GET /auth/me': [200, READ_ONLY],
      'GET /items': [200, [item()]],
      'GET /items/:id': [200, item()],
      'GET /items/:id/movements': page([]),
    })
    renderApp('/items')

    expect(await screen.findByText('Fava beans')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New item' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Actions/ })).not.toBeInTheDocument()
  })

  it('item page: no stock buttons for a read-only user', async () => {
    mockApi({
      'GET /auth/me': [200, READ_ONLY],
      'GET /items/:id': [200, item()],
      'GET /items/:id/movements': page([]),
    })
    renderApp('/items/1')

    expect(await screen.findByRole('heading', { name: '1 · Fava beans' })).toBeInTheDocument()
    for (const name of ['Opening stock', 'Receive stock', 'Adjust stock']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    }
  })

  it('customers: no new or edit for a read-only user', async () => {
    mockApi({ 'GET /auth/me': [200, READ_ONLY], 'GET /customers': [200, [customer()]] })
    renderApp('/customers')

    expect(await screen.findByText(customer().name)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'New customer' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Actions/ })).not.toBeInTheDocument()
  })

  it('delivery notes: no new note or draft menu for a read-only user', async () => {
    mockApi({
      'GET /auth/me': [200, READ_ONLY],
      'GET /delivery-notes': page([noteSummary({ number: null, status: 'draft' })]),
    })
    renderApp('/delivery-notes')

    expect(await screen.findByText('PO-1001')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'New delivery note' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Actions/ })).not.toBeInTheDocument()
  })

  it('a clerk may confirm a draft but not cancel a confirmed note', async () => {
    const confirmed = deliveryNote({ id: 8, number: 12, status: 'confirmed', total_cost: '0', profit: '0' })
    mockApi({
      'GET /auth/me': [200, CLERK],
      'GET /delivery-notes/7': [200, deliveryNote()],
      'GET /delivery-notes/8': [200, confirmed],
    })
    const { router } = renderApp('/delivery-notes/7')

    expect(await screen.findByRole('button', { name: 'Confirm delivery' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Edit' })).toBeInTheDocument()

    await router.navigate('/delivery-notes/8')
    expect(await screen.findByRole('heading', { name: 'Delivery note 12' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel delivery note' })).not.toBeInTheDocument()
  })

  it('only users who may see the activity log get its menu entry', async () => {
    mockApi({ 'GET /auth/me': [200, READ_ONLY], 'GET /items': [200, []] })
    renderApp('/items')

    expect(await screen.findByRole('link', { name: 'Items' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Activity log' })).not.toBeInTheDocument()
  })
})
