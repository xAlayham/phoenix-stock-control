import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, NetworkError, api } from './client'

function respond(status: number, body: unknown) {
  return vi.fn().mockResolvedValue(
    new Response(typeof body === 'string' ? body : JSON.stringify(body), { status }),
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('api client', () => {
  it('returns the JSON body of a successful response', async () => {
    vi.stubGlobal('fetch', respond(200, [{ id: 1 }]))

    await expect(api('/items')).resolves.toEqual([{ id: 1 }])
  })

  it('prefixes /api and adds query parameters, skipping empty ones', async () => {
    const fetch = respond(200, [])
    vi.stubGlobal('fetch', fetch)

    await api('/items', { query: { q: 'cumin', include_inactive: true, empty: '', none: undefined } })

    expect(fetch).toHaveBeenCalledWith('/api/items?q=cumin&include_inactive=true', expect.anything())
  })

  it('sends a JSON body', async () => {
    const fetch = respond(201, { id: 7 })
    vi.stubGlobal('fetch', fetch)

    await api('/items', { method: 'POST', body: { code: 7 } })

    const [, init] = fetch.mock.calls[0]
    expect(init.method).toBe('POST')
    expect(init.headers).toEqual({ 'Content-Type': 'application/json' })
    expect(init.body).toBe('{"code":7}')
  })

  it('sends an idempotency key as a header when given one', async () => {
    const fetch = respond(201, { id: 7 })
    vi.stubGlobal('fetch', fetch)

    await api('/items/1/receipts', { method: 'POST', body: {}, idempotencyKey: 'abc-123' })

    const [, init] = fetch.mock.calls[0]
    expect(init.headers).toEqual({
      'Content-Type': 'application/json',
      'Idempotency-Key': 'abc-123',
    })
  })

  it('returns nothing for a 204 No Content response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))

    await expect(api('/delivery-notes/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('turns the backend error format into an ApiError with its code', async () => {
    vi.stubGlobal(
      'fetch',
      respond(409, { error: { code: 'item_code_taken', message: 'An item with this code already exists' } }),
    )

    const error = await api('/items').catch((e: unknown) => e)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 409, code: 'item_code_taken', fields: [] })
  })

  it('keeps the field errors of a validation error', async () => {
    const fields = [{ field: 'code', code: 'greater_than', message: 'Input should be greater than 0' }]
    vi.stubGlobal(
      'fetch',
      respond(422, { error: { code: 'validation_error', message: 'Invalid request', fields } }),
    )

    const error = await api('/items').catch((e: unknown) => e)

    expect(error).toMatchObject({ code: 'validation_error', fields })
  })

  it("keeps an error's details", async () => {
    const details = [{ item_id: 1, item_code: 1, requested: '500.000', available: '400.000' }]
    vi.stubGlobal(
      'fetch',
      respond(409, { error: { code: 'insufficient_stock', message: '...', details } }),
    )

    const error = await api('/delivery-notes/1/confirm', { method: 'POST' }).catch((e: unknown) => e)

    expect(error).toMatchObject({ code: 'insufficient_stock', details })
  })

  it('handles an error that is not in the backend format', async () => {
    vi.stubGlobal('fetch', respond(502, '<html>Bad gateway</html>'))

    const error = await api('/items').catch((e: unknown) => e)

    expect(error).toMatchObject({ status: 502, code: 'http_error' })
  })

  it('raises a NetworkError when the server cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(api('/items')).rejects.toBeInstanceOf(NetworkError)
  })
})
