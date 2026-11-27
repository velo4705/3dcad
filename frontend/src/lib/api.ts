// In production the Vercel service rewrite sends /api/(.*) to the backend
// service on the same origin, so an empty base is correct there. Local
// development can still point at a standalone backend with VITE_API_URL.
// Placeholder values from hosting dashboards must never become fetch targets.
const PLACEHOLDERS = [
  '',
  '<your-backend-host>',
  'https://<your-backend-host>',
  'http://<your-backend-host>',
  'your-backend-host',
]
const RAW_BASE = (import.meta.env.VITE_API_URL ?? '').trim()
const BASE_URL = PLACEHOLDERS.includes(RAW_BASE) ? '' : RAW_BASE.replace(/\/+$/, '')
const API_PREFIX = '/api/v1'

export const apiBaseUrl = BASE_URL
export const apiEndpoint = (path: string): string =>
  `${BASE_URL}${API_PREFIX}${path.startsWith('/') ? path : `/${path}`}`

/**
 * Resolve a URL returned by the API (e.g. a generated GLB download link).
 * Handles absolute URLs, full `/api/...` paths and bare conversion paths.
 */
export const resolveApiUrl = (path: string): string => {
  if (/^(https?:|data:|blob:)/i.test(path)) return path
  const normalized = path.startsWith('/') ? path : `/${path}`
  if (normalized.startsWith('/api/')) return `${BASE_URL}${normalized}`
  return apiEndpoint(normalized)
}

export class ApiError extends Error {
  readonly status: number
  readonly details: unknown

  constructor(message: string, status: number, details?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.details = details
  }
}

function errorMessage(body: unknown, fallback: string): string {
  if (typeof body === 'string' && body.trim()) return body
  if (body && typeof body === 'object') {
    const record = body as Record<string, unknown>
    for (const key of ['detail', 'message', 'error']) {
      const value = record[key]
      if (typeof value === 'string' && value.trim()) return value
    }
  }
  return fallback
}

async function parseBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) return null
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

type RequestOptions = Omit<RequestInit, 'body'> & { body?: BodyInit | null }

async function request<T>(path: string, init: RequestOptions = {}): Promise<T> {
  const { headers, ...rest } = init
  let response: Response
  try {
    response = await fetch(apiEndpoint(path), {
      ...rest,
      headers: {
        Accept: 'application/json',
        ...(headers as Record<string, string> | undefined),
      },
    })
  } catch (cause) {
    const detail = cause instanceof Error ? cause.message : 'Unknown network error'
    throw new ApiError(
      `Cannot reach the API${BASE_URL ? ` at ${BASE_URL}` : ''}. Check the backend service, then retry. (${detail})`,
      0,
      cause,
    )
  }

  if (!response.ok) {
    const body = await parseBody(response)
    throw new ApiError(
      errorMessage(body, `Request failed with status ${response.status}`),
      response.status,
      body,
    )
  }

  const body = await parseBody(response)
  return body as T
}

function jsonInit(method: string, payload?: unknown): RequestOptions {
  const init: RequestOptions = { method }
  if (payload !== undefined) {
    init.body = JSON.stringify(payload)
    init.headers = { 'Content-Type': 'application/json' }
  }
  return init
}

export const api = {
  get: <T>(path: string) => request<T>(path, { method: 'GET' }),

  post: <T>(path: string, payload?: unknown) =>
    request<T>(path, jsonInit('POST', payload)),

  patch: <T>(path: string, payload?: unknown) =>
    request<T>(path, jsonInit('PATCH', payload)),

  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),

  /** multipart/form-data upload — never set Content-Type manually. */
  postForm: <T>(path: string, form: FormData) =>
    request<T>(path, { method: 'POST', body: form }),

  /** For the task-prompt download endpoint, which returns plain text. */
  getText: async (path: string): Promise<string> => {
    const response = await fetch(apiEndpoint(path), {
      method: 'GET',
      headers: { Accept: 'text/plain' },
    })
    if (!response.ok) {
      const body = await parseBody(response)
      throw new ApiError(
        errorMessage(body, `Download failed with status ${response.status}`),
        response.status,
        body,
      )
    }
    return response.text()
  },

  /** Binary fetch for generated exports (OBJ/GLB/STL) or other file endpoints. */
  getBlob: async (path: string): Promise<Blob> => {
    let response: Response
    try {
      response = await fetch(resolveApiUrl(path), {
        method: 'GET',
        headers: { Accept: 'application/octet-stream' },
      })
    } catch (cause) {
      const detail = cause instanceof Error ? cause.message : 'Unknown network error'
      throw new ApiError(`Could not download the file. (${detail})`, 0, cause)
    }
    if (!response.ok) {
      const body = await parseBody(response)
      throw new ApiError(
        errorMessage(body, `Download failed with status ${response.status}`),
        response.status,
        body,
      )
    }
    return response.blob()
  },

  /** Fetch a binary export and trigger a browser save with a sensible name. */
  download: async (path: string, filename: string): Promise<void> => {
    const blob = await api.getBlob(path)
    const url = URL.createObjectURL(blob)
    try {
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = filename
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
    } finally {
      URL.revokeObjectURL(url)
    }
  },
}

export function describeError(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return 'Something went wrong. Please try again.'
}
