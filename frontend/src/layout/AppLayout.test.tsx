import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { mockApi } from '../test/mockApi'
import { renderApp } from '../test/render'
import { PHONE_QUERY } from './AppLayout'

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

describe('app shell on a phone', () => {
  beforeEach(() => {
    mockApi({ 'GET /items': [200, []] })
    // jsdom has no screen size: say yes to the phone media query only.
    const real = window.matchMedia
    vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => ({
      ...real(query),
      matches: query === PHONE_QUERY,
    }))
  })
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('keeps the header to one line: the language switch moves into the menu', async () => {
    renderApp('/items')
    await screen.findByRole('heading', { name: 'Items' })

    const header = within(screen.getByRole('banner'))
    expect(header.queryByText('العربية')).not.toBeInTheDocument()
    expect(within(screen.getByRole('navigation')).getByText('العربية')).toBeInTheDocument()
  })

  it('shows the user as an icon, still named, with the name inside the menu', async () => {
    renderApp('/items')
    await screen.findByRole('heading', { name: 'Items' })

    const user = within(screen.getByRole('banner')).getByRole('button', { name: 'Abu Khalid' })
    expect(user).not.toHaveTextContent('Abu Khalid')

    await userEvent.click(user)
    expect(await screen.findByRole('menuitem', { name: 'Log out' })).toBeInTheDocument()
    expect(screen.getByText('Abu Khalid')).toBeInTheDocument()
  })
})
