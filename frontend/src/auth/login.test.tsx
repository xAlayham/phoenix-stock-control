import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { item, me } from '../test/fixtures'
import { type ApiCall, apiError, mockApi } from '../test/mockApi'
import { renderApp } from '../test/render'

const ADMIN = me()

async function logIn(username = 'admin', password = 'phoenix-dev-password') {
  await userEvent.type(await screen.findByLabelText('Username'), username)
  await userEvent.type(screen.getByLabelText('Password'), password)
  await userEvent.click(screen.getByRole('button', { name: 'Log in' }))
}

const posts = (calls: ApiCall[], path: string) =>
  calls.filter((call) => call.method === 'POST' && call.path === path)

describe('logging in', () => {
  it('sends a logged-out visitor to the login page, then back where they were going', async () => {
    let loggedIn = false
    const { calls } = mockApi({
      'GET /auth/me': () => (loggedIn ? [200, ADMIN] : apiError(401, 'not_authenticated')),
      'POST /auth/login': () => {
        loggedIn = true
        return [200, ADMIN]
      },
      'GET /items/:id': [200, item()],
      'GET /items/:id/movements': [200, { items: [], next_before_id: null }],
    })
    const { router } = renderApp('/items/1')

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')

    await logIn(' admin ')

    expect(await screen.findByRole('heading', { name: '1 · Fava beans' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/items/1')
    expect(posts(calls, '/auth/login')[0].body).toEqual({
      username: ' admin ', // the backend ignores case and spaces
      password: 'phoenix-dev-password',
    })
  })

  it('says so when the username or password is wrong, and clears the password', async () => {
    mockApi({
      'GET /auth/me': apiError(401, 'not_authenticated'),
      'POST /auth/login': apiError(401, 'invalid_credentials'),
    })
    renderApp('/login')

    await logIn('admin', 'not it')

    expect(await screen.findByText('Wrong username or password')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveValue('')
    expect(screen.getByLabelText('Username')).toHaveValue('admin')
  })

  it('says how long to wait after too many wrong passwords', async () => {
    mockApi({
      'GET /auth/me': apiError(401, 'not_authenticated'),
      'POST /auth/login': [
        429,
        {
          error: {
            code: 'too_many_attempts',
            message: '...',
            details: { retry_after_seconds: 600 },
          },
        },
      ],
    })
    renderApp('/login')

    await logIn()

    expect(
      await screen.findByText('Too many wrong passwords. Try again in 10 minutes.'),
    ).toBeInTheDocument()
  })

  it('needs both fields', async () => {
    const { calls } = mockApi({ 'GET /auth/me': apiError(401, 'not_authenticated') })
    renderApp('/login')

    await userEvent.click(await screen.findByRole('button', { name: 'Log in' }))

    expect(screen.getAllByText('Required')).toHaveLength(2)
    expect(posts(calls, '/auth/login')).toHaveLength(0)
  })

  it('skips the login page when already logged in', async () => {
    mockApi({ 'GET /items': [200, []] })
    const { router } = renderApp('/login')

    expect(await screen.findByRole('heading', { name: 'Items' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/items')
  })
})

describe('being logged in', () => {
  it('shows who is logged in', async () => {
    mockApi({ 'GET /items': [200, []] })
    renderApp('/items')

    expect(await screen.findByRole('button', { name: 'Abu Khalid' })).toBeInTheDocument()
  })

  it('goes to the login page when the session runs out mid-use', async () => {
    let expired = false
    mockApi({
      'GET /auth/me': () => (expired ? apiError(401, 'not_authenticated') : [200, ADMIN]),
      'GET /items': () => (expired ? apiError(401, 'not_authenticated') : [200, []]),
      'GET /customers': apiError(401, 'not_authenticated'),
    })
    const { router } = renderApp('/items')
    await screen.findByRole('heading', { name: 'Items' })
    expired = true

    await userEvent.click(screen.getByRole('link', { name: 'Customers' }))

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
  })

  it('shows an error, not the login page, when the server is unreachable', async () => {
    mockApi({
      'GET /auth/me': () => {
        throw new TypeError('Failed to fetch')
      },
    })
    renderApp('/items')

    // Network errors are retried once first, after a second.
    expect(
      await screen.findByText("Can't reach the server. Is the backend running?", {}, { timeout: 3000 }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Log in' })).not.toBeInTheDocument()
  })
})

describe('logging out', () => {
  it('ends the session and forgets what the last user saw', async () => {
    let loggedIn = true
    let loggedOutOnce = false
    const { calls } = mockApi({
      'GET /auth/me': () => (loggedIn ? [200, ADMIN] : apiError(401, 'not_authenticated')),
      'POST /auth/logout': () => {
        loggedIn = false
        loggedOutOnce = true
        return [204, null]
      },
      'POST /auth/login': () => {
        loggedIn = true
        return [200, ADMIN]
      },
      // After the logout, the list never arrives: anything shown would come from the cache.
      'GET /items': () => (loggedOutOnce ? new Promise(() => {}) : [200, [item()]]),
    })
    renderApp('/items')
    expect(await screen.findByText('Fava beans')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Abu Khalid' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Log out' }))

    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
    expect(posts(calls, '/auth/logout')).toHaveLength(1)

    await logIn()
    expect(await screen.findByRole('heading', { name: 'Items' })).toBeInTheDocument()
    expect(screen.queryByText('Fava beans')).not.toBeInTheDocument()
  })
})

describe('changing your password', () => {
  async function openDialog() {
    await userEvent.click(await screen.findByRole('button', { name: 'Abu Khalid' }))
    await userEvent.click(await screen.findByRole('menuitem', { name: 'Change password' }))
    return within(await screen.findByRole('dialog', { name: 'Change password' }))
  }

  async function fill(
    dialog: ReturnType<typeof within>,
    current: string,
    next: string,
    repeat = next,
  ) {
    await userEvent.type(dialog.getByLabelText('Current password'), current)
    await userEvent.type(dialog.getByLabelText('New password'), next)
    await userEvent.type(dialog.getByLabelText('Repeat the new password'), repeat)
    await userEvent.click(dialog.getByRole('button', { name: 'Save' }))
  }

  it('changes it', async () => {
    const { calls } = mockApi({ 'GET /items': [200, []], 'POST /auth/password': [204, null] })
    renderApp('/items')
    const dialog = await openDialog()

    await fill(dialog, 'old password', 'a brand new password')

    expect(await screen.findByText('Password changed')).toBeInTheDocument()
    expect(posts(calls, '/auth/password')[0].body).toEqual({
      current_password: 'old password',
      new_password: 'a brand new password',
    })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('checks the new password before sending it', async () => {
    const { calls } = mockApi({ 'GET /items': [200, []] })
    renderApp('/items')
    const dialog = await openDialog()

    await fill(dialog, 'old password', 'short', 'shorter')

    expect(dialog.getByText('At least 10 characters')).toBeInTheDocument()
    expect(dialog.getByText("The passwords don't match")).toBeInTheDocument()
    expect(posts(calls, '/auth/password')).toHaveLength(0)
  })

  it('says when the current password is wrong', async () => {
    mockApi({ 'GET /items': [200, []], 'POST /auth/password': apiError(422, 'wrong_password') })
    renderApp('/items')
    const dialog = await openDialog()

    await fill(dialog, 'not it', 'a brand new password')

    expect(await dialog.findByText("This isn't your current password")).toBeInTheDocument()
  })
})
