import type { AgentProfile, HealthResponse } from './models.ts'

const DEFAULT_BASE_URL = 'http://127.0.0.1:8765'
const REQUEST_TIMEOUT_MS = 5_000

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || DEFAULT_BASE_URL).replace(
  /\/+$/,
  '',
)

/**
 * Error único del cliente. `status === null` significa que no hubo respuesta
 * HTTP (backend apagado, timeout, CORS): es el caso en que la UI cae a mocks.
 */
export class ApiError extends Error {
  status: number | null
  detail: unknown

  constructor(message: string, status: number | null, detail?: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }

  get isNetworkError() {
    return this.status === null
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | number | boolean | null | undefined>
  signal?: AbortSignal
}

function buildUrl(path: string, query?: RequestOptions['query']) {
  const url = new URL(API_BASE_URL + path)
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined) url.searchParams.set(key, String(value))
  }
  return url
}

// FastAPI responde los errores como { detail: string | ValidationError[] }.
function describeDetail(detail: unknown, fallback: string) {
  if (typeof detail === 'string') return detail
  if (detail !== null && detail !== undefined) return JSON.stringify(detail)
  return fallback
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, signal } = options
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS)

  let response: Response
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    })
  } catch (cause) {
    // Una cancelación de TanStack Query no es un fallo del backend: se propaga tal cual.
    if (signal?.aborted) throw cause
    const reason = timeout.aborted
      ? `sin respuesta tras ${REQUEST_TIMEOUT_MS / 1000} s`
      : 'no se pudo conectar'
    throw new ApiError(`Backend no disponible en ${API_BASE_URL} (${reason})`, null, cause)
  }

  if (response.status === 204) return undefined as T

  const text = await response.text()
  let payload: unknown = text
  try {
    payload = text ? JSON.parse(text) : undefined
  } catch {
    // Respuesta no JSON (p. ej. un 502 de un proxy): se conserva el texto como detalle.
  }

  if (!response.ok) {
    const detail =
      typeof payload === 'object' && payload !== null && 'detail' in payload
        ? payload.detail
        : payload
    throw new ApiError(
      describeDetail(detail, `Error HTTP ${response.status}`),
      response.status,
      detail,
    )
  }

  return payload as T
}

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>('/health', { signal }),
  listProfiles: (signal?: AbortSignal) => request<AgentProfile[]>('/profiles', { signal }),
}
