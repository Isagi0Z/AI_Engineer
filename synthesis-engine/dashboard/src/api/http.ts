/**
 * Minimal fetch wrapper for orchestration API calls.
 */

const API_BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? ''
const API_PREFIX = '/api'

export class ApiError extends Error {
  readonly status: number
  readonly body: string

  constructor(status: number, body: string) {
    super(body || `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

function url(path: string, query?: Record<string, string | undefined>): string {
  const base = path.startsWith('http') ? path : `${API_BASE}${API_PREFIX}${path}`
  if (!query) return base
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== '') params.set(k, v)
  }
  const qs = params.toString()
  return qs ? `${base}?${qs}` : base
}

export async function apiFetch<T>(
  path: string,
  init?: RequestInit & { query?: Record<string, string | undefined> },
): Promise<T> {
  const { query, ...rest } = init ?? {}
  const res = await fetch(url(path, query), {
    ...rest,
    headers: {
      Accept: 'application/json',
      ...(rest.body ? { 'Content-Type': 'application/json' } : {}),
      ...rest.headers,
    },
  })

  if (!res.ok) {
    const text = await res.text()
    throw new ApiError(res.status, text)
  }

  if (res.status === 204) {
    return undefined as T
  }

  return res.json() as Promise<T>
}

export async function apiPost<T>(path: string, body: unknown): Promise<T> {
  return apiFetch<T>(path, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export async function apiGet<T>(
  path: string,
  query?: Record<string, string | undefined>,
): Promise<T> {
  return apiFetch<T>(path, { method: 'GET', query })
}
