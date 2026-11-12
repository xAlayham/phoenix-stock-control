import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'

import { mockApi } from '../test/mockApi'
import { renderApp } from '../test/render'

describe('app shell', () => {
  beforeEach(() => {
    mockApi({ 'GET /items': [200, []], 'GET /customers': [200, []] })
  })

  it('opens on the items page', async () => {
    const { router } = renderApp('/')

    expect(await screen.findByRole('heading', { name: 'Items' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/items')
  })

  it('navigates with the side menu', async () => {
    const { router } = renderApp('/items')

    await userEvent.click(await screen.findByRole('link', { name: 'Customers' }))

    expect(await screen.findByRole('heading', { name: 'Customers' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/customers')
  })

  it('shows a not-found page for unknown addresses', async () => {
    renderApp('/no-such-page')

    expect(await screen.findByText('Page not found.')).toBeInTheDocument()
  })

  it('switches to Arabic and flips the page right-to-left', async () => {
    renderApp('/items')

    await userEvent.click(await screen.findByText('العربية'))

    expect(await screen.findByRole('link', { name: 'الأصناف' })).toBeInTheDocument()
    expect(document.documentElement.dir).toBe('rtl')
    expect(document.documentElement.lang).toBe('ar')
  })

  it('remembers the language for the next visit', async () => {
    renderApp('/items')

    await userEvent.click(await screen.findByText('العربية'))

    expect(localStorage.getItem('language')).toBe('ar')
  })

  it('switches back to English left-to-right', async () => {
    renderApp('/items')
    await userEvent.click(await screen.findByText('العربية'))

    await userEvent.click(screen.getByText('English'))

    expect(await screen.findByRole('link', { name: 'Items' })).toBeInTheDocument()
    expect(document.documentElement.dir).toBe('ltr')
  })
})
