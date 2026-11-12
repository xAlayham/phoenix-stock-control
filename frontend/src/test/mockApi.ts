import { vi } from 'vitest'

import { me } from './fixtures'

export interface ApiCall {
  method: string
  path: string
  query: Record<string, string>
  body: unknown
  headers: Record<string, string>
}

type Reply = [status: number, body: unknown]
type Handler = (call: ApiCall) => Reply | Promise<Reply>

/**
 * Replace fetch with a fake backend for one test. Routes are "METHOD /path",
 * where the path may use :id for one segment, e.g. "PATCH /items/:id".
 * Unmatched requests fail the test loudly. Every call is recorded in `calls`.
 *
 * Unless a test says otherwise, an admin is logged in ("GET /auth/me").
 */
export function mockApi(routes: Record<string, Handler | Reply>) {
  const calls: ApiCall[] = []
  const withLogin: Record<string, Handler | Reply> = { 'GET /auth/me': [200, me()], ...routes }
  const compiled = Object.entries(withLogin).map(([route, handler]) => {
    const [method, pattern] = route.split(' ')
    const regex = new RegExp(`^${pattern.replace(/:\w+/g, '[^/]+')}$`)
    return { method, regex, handler }
  })

  const fetch = vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(input, 'http://localhost')
    const call: ApiCall = {
      method: init?.method ?? 'GET',
      path: url.pathname.replace(/^\/api/, ''),
      query: Object.fromEntries(url.searchParams),
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
      headers: (init?.headers as Record<string, string> | undefined) ?? {},
    }
    calls.push(call)
    const route = compiled.find((r) => r.method === call.method && r.regex.test(call.path))
    if (!route) throw new Error(`Unexpected API call: ${call.method} ${call.path}`)
    const [status, body] =
      typeof route.handler === 'function' ? await route.handler(call) : route.handler
    // A 204 (No Content) response can't have a body.
    return new Response(status === 204 ? null : JSON.stringify(body), { status })
  })
  vi.stubGlobal('fetch', fetch)
  return { calls }
}

export function apiError(status: number, code: string, fields: unknown[] = []): Reply {
  return [status, { error: { code, message: code, ...(fields.length ? { fields } : {}) } }]
}
