/**
 * Talks to the FastAPI backend. In development, Vite forwards /api to it.
 *
 * The backend returns every error as {"error": {"code", "message", "fields"?}}.
 * Failed calls throw an ApiError carrying that code, so screens can show a
 * translated message for it.
 */

export const API_BASE = '/api'

export interface FieldError {
  field: string
  code: string
  message: string
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: FieldError[]

  constructor(status: number, code: string, message: string, fields: FieldError[] = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

/** Thrown when the request never got an answer: backend down, no network. */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super('Network error', { cause })
    this.name = 'NetworkError'
  }
}

type Query = Record<string, string | number | boolean | null | undefined>

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  query?: Query
  body?: unknown
}

function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== '') params.set(key, String(value))
  }
  const search = params.toString()
  return `${API_BASE}${path}${search ? `?${search}` : ''}`
}

async function toApiError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    const error = body?.error
    if (error && typeof error.code === 'string') {
      return new ApiError(response.status, error.code, error.message ?? '', error.fields ?? [])
    }
  } catch {
    // Not our JSON error format, e.g. a proxy's HTML error page.
  }
  return new ApiError(response.status, 'http_error', response.statusText)
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', query, body } = options
  let response: Response
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (cause) {
    throw new NetworkError(cause)
  }
  if (!response.ok) throw await toApiError(response)
  return (await response.json()) as T
}
