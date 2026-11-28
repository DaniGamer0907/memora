import type {
  AgentProfile,
  ApproveRequest,
  BenchmarkRunRequest,
  BenchmarkRunResponse,
  EventListResponse,
  GraphResponse,
  HealthResponse,
  IngestRequest,
  IngestResponse,
  Memory,
  MemoryKind,
  MemoryListResponse,
  MemoryScope,
  MemoryStatus,
  MemoryUpdate,
  MemoryVersionsResponse,
  ProfileCreate,
  ProfileUpdate,
  ProvidersResponse,
  ProviderTestResponse,
  RetrieveRequest,
  RetrieveResponse,
} from './models.ts'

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

  /** 501: el endpoint existe en el contrato pero el backend aún no lo implementa. */
  get isNotImplemented() {
    return this.status === 501
  }
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | number | boolean | null | undefined>
  signal?: AbortSignal
  /** Por defecto REQUEST_TIMEOUT_MS; más alto para operaciones largas. */
  timeoutMs?: number
}

// Benchmark y prueba de proveedor pueden llamar a un LLM local en CPU.
const LONG_REQUEST_TIMEOUT_MS = 120_000

function buildUrl(path: string, query?: RequestOptions['query']) {
  const url = new URL(API_BASE_URL + path)
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== null && value !== undefined) url.searchParams.set(key, String(value))
  }
  return url
}

type ValidationIssue = { loc?: unknown[]; msg?: string }

// FastAPI responde los errores como { detail: string | ValidationError[] }.
// Un 422 se resume como «campo: mensaje» (el backend no devuelve el valor rechazado).
function describeDetail(detail: unknown, fallback: string) {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return (detail as ValidationIssue[])
      .map((issue) => {
        const field = (issue.loc ?? []).filter((part) => part !== 'body').join('.')
        return field ? `${field}: ${issue.msg ?? 'valor no válido'}` : (issue.msg ?? 'valor no válido')
      })
      .join(' · ')
  }
  if (detail !== null && detail !== undefined) return JSON.stringify(detail)
  return fallback
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, query, signal, timeoutMs = REQUEST_TIMEOUT_MS } = options
  const timeout = AbortSignal.timeout(timeoutMs)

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
      ? `sin respuesta tras ${timeoutMs / 1000} s`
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

/** Filtros de GET /memories (backend/src/memora/api/routers/memories.py). */
export type MemoryFilters = {
  profile_id?: string
  status?: MemoryStatus
  category?: string
  kind?: MemoryKind
  scope?: MemoryScope
  q?: string
  limit?: number
  offset?: number
}

/** Filtros de GET /graph (api/routers/graph.py). */
export type GraphFilters = {
  profile_id?: string
  include_inactive?: boolean
  min_weight?: number
}

/** Filtros de GET /events (api/routers/events.py). */
export type EventFilters = {
  profile_id?: string
  event_type?: string
  memory_id?: string
  limit?: number
  offset?: number
}

const memoryPath = (id: string) => `/memories/${encodeURIComponent(id)}`

export const api = {
  health: (signal?: AbortSignal) => request<HealthResponse>('/health', { signal }),
  listProfiles: (signal?: AbortSignal) => request<AgentProfile[]>('/profiles', { signal }),
  createProfile: (body: ProfileCreate) =>
    request<AgentProfile>('/profiles', { method: 'POST', body }),
  updateProfile: (id: string, body: ProfileUpdate) =>
    request<AgentProfile>(`/profiles/${encodeURIComponent(id)}`, { method: 'PATCH', body }),

  graph: (filters: GraphFilters, signal?: AbortSignal) =>
    request<GraphResponse>('/graph', { query: filters, signal }),
  listEvents: (filters: EventFilters, signal?: AbortSignal) =>
    request<EventListResponse>('/events', { query: filters, signal }),

  listProviders: (signal?: AbortSignal) => request<ProvidersResponse>('/providers', { signal }),
  testProvider: (provider: string | null) =>
    request<ProviderTestResponse>('/providers/test', {
      method: 'POST',
      body: { provider },
      timeoutMs: LONG_REQUEST_TIMEOUT_MS,
    }),

  runBenchmark: (body: BenchmarkRunRequest) =>
    request<BenchmarkRunResponse>('/benchmarks/run', {
      method: 'POST',
      body,
      timeoutMs: LONG_REQUEST_TIMEOUT_MS,
    }),

  listMemories: (filters: MemoryFilters, signal?: AbortSignal) =>
    request<MemoryListResponse>('/memories', { query: filters, signal }),
  ingest: (body: IngestRequest) =>
    request<IngestResponse>('/memories/ingest', { method: 'POST', body }),
  retrieve: (body: RetrieveRequest) =>
    request<RetrieveResponse>('/memories/retrieve', { method: 'POST', body }),
  approveMemory: (id: string, body: ApproveRequest) =>
    request<Memory>(`${memoryPath(id)}/approve`, { method: 'POST', body }),
  updateMemory: (id: string, body: MemoryUpdate) =>
    request<Memory>(memoryPath(id), { method: 'PATCH', body }),
  archiveMemory: (id: string, reason: string | null) =>
    request<Memory>(`${memoryPath(id)}/archive`, { method: 'POST', body: { reason } }),
  deleteMemory: (id: string) =>
    request<{ id: string; deleted?: boolean }>(memoryPath(id), { method: 'DELETE' }),
  memoryVersions: (id: string, signal?: AbortSignal) =>
    request<MemoryVersionsResponse>(`${memoryPath(id)}/versions`, { signal }),
}
