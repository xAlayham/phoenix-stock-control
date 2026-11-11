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
  /** Extra data about the error, e.g. which lines are short of stock. */
  readonly details: unknown

  constructor(
    status: number,
    code: string,
    message: string,
    fields: FieldError[] = [],
    details: unknown = undefined,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
    this.details = details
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
  /**
   * Sent as the Idempotency-Key header. Use one key per user action and reuse it
   * for retries of that action: the server then does the action at most once.
   */
  idempotencyKey?: string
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
      return new ApiError(
        response.status,
        error.code,
        error.message ?? '',
        error.fields ?? [],
        error.details,
      )
    }
  } catch {
    // Not our JSON error format, e.g. a proxy's HTML error page.
  }
  return new ApiError(response.status, 'http_error', response.statusText)
}

export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', query, body, idempotencyKey } = options
  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey
  let response: Response
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers: Object.keys(headers).length > 0 ? headers : undefined,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (cause) {
    throw new NetworkError(cause)
  }
  if (!response.ok) throw await toApiError(response)
  // 204 No Content (e.g. after a delete) has no body to read.
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}
