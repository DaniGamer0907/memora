import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  api,
  ApiError,
  type EventFilters,
  type GraphFilters,
  type MemoryFilters,
} from './client.ts'
import { mockGraph, mockMemories, mockProfiles } from './mocks.ts'
import type {
  AgentProfile,
  BenchmarkRunRequest,
  GraphResponse,
  IngestRequest,
  Memory,
  MemoryUpdate,
  ProfileCreate,
  ProfileUpdate,
  RetrieveRequest,
} from './models.ts'

export const queryKeys = {
  health: ['health'] as const,
  profiles: ['profiles'] as const,
  memories: ['memories'] as const,
  memoryList: (filters: MemoryFilters) => ['memories', 'list', filters] as const,
  memoryVersions: (id: string) => ['memories', 'versions', id] as const,
  graph: ['graph'] as const,
  graphView: (filters: GraphFilters) => ['graph', filters] as const,
  events: ['events'] as const,
  eventList: (filters: EventFilters) => ['events', filters] as const,
  providers: ['providers'] as const,
}

const HEALTH_POLL_MS = 10_000

export function useHealth() {
  return useQuery({
    queryKey: queryKeys.health,
    queryFn: ({ signal }) => api.health(signal),
    refetchInterval: HEALTH_POLL_MS,
    staleTime: 0,
  })
}

export type ProfilesResult = {
  profiles: AgentProfile[]
  /** true cuando `profiles` son los datos de demo y no los del backend. */
  isMock: boolean
  isLoading: boolean
  /** Error HTTP real del backend (no se enmascara con mocks). */
  error: ApiError | null
  refetch: () => void
}

/**
 * Perfiles del backend. Solo si el backend no responde (error de red) se
 * devuelven los mocks, marcados con `isMock` para que la UI los etiquete.
 * Un error HTTP (4xx/5xx) se expone como error: el backend está vivo y
 * taparlo con datos de demo sería engañoso.
 */
export function useProfiles(): ProfilesResult {
  const query = useQuery({
    queryKey: queryKeys.profiles,
    queryFn: ({ signal }) => api.listProfiles(signal),
  })

  const error = query.error instanceof ApiError ? query.error : null
  const backendDown = error?.isNetworkError ?? false

  return {
    profiles: query.data ?? (backendDown ? mockProfiles : []),
    isMock: query.data === undefined && backendDown,
    isLoading: query.isPending,
    error: backendDown ? null : error,
    refetch: () => void query.refetch(),
  }
}

export type MemoriesResult = {
  memories: Memory[]
  total: number
  /** true cuando `memories` son los datos de demo y no los del backend. */
  isMock: boolean
  isLoading: boolean
  isFetching: boolean
  /** Error HTTP real del backend (incluido 501); no se enmascara con mocks. */
  error: ApiError | null
  refetch: () => void
}

/**
 * Filtra los mocks en el navegador solo para que los filtros de la UI sean
 * coherentes al mostrarlos. No es la búsqueda del motor: eso lo hace el backend.
 */
function filterMocks(filters: MemoryFilters): Memory[] {
  const q = filters.q?.trim().toLowerCase()
  return mockMemories.filter(
    (memory) =>
      (!filters.profile_id || memory.profile_id === filters.profile_id) &&
      (!filters.status || memory.status === filters.status) &&
      (!filters.category || memory.category === filters.category) &&
      (!filters.kind || memory.kind === filters.kind) &&
      (!filters.scope || memory.scope === filters.scope) &&
      (!q || memory.content.toLowerCase().includes(q)),
  )
}

/** GET /memories con la misma política de fallback a mocks que useProfiles. */
export function useMemories(filters: MemoryFilters): MemoriesResult {
  const query = useQuery({
    queryKey: queryKeys.memoryList(filters),
    queryFn: ({ signal }) => api.listMemories(filters, signal),
    placeholderData: keepPreviousData,
  })

  const error = query.error instanceof ApiError ? query.error : null
  const backendDown = error?.isNetworkError ?? false
  const mocks = backendDown ? filterMocks(filters) : []

  return {
    memories: query.data?.items ?? mocks,
    total: query.data?.total ?? mocks.length,
    isMock: query.data === undefined && backendDown,
    isLoading: query.isPending,
    isFetching: query.isFetching,
    error: backendDown ? null : error,
    refetch: () => void query.refetch(),
  }
}

/** Historial de versiones. Sin mocks: el dataset de demo no trae versiones. */
export function useMemoryVersions(memoryId: string | null) {
  return useQuery({
    queryKey: queryKeys.memoryVersions(memoryId ?? ''),
    queryFn: ({ signal }) => api.memoryVersions(memoryId!, signal),
    enabled: memoryId !== null,
  })
}

/** Tras cambiar recuerdos se invalidan las vistas que dependen de ellos. */
function useInvalidateMemories() {
  const client = useQueryClient()
  return () =>
    Promise.all([
      client.invalidateQueries({ queryKey: queryKeys.memories }),
      client.invalidateQueries({ queryKey: queryKeys.graph }),
      client.invalidateQueries({ queryKey: queryKeys.events }),
    ])
}

export function useIngest() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: (body: IngestRequest) => api.ingest(body),
    onSuccess: invalidate,
  })
}

/** POST /memories/retrieve. Mutación: cada consulta es una acción explícita del usuario. */
export function useRetrieve() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: (body: RetrieveRequest) => api.retrieve(body),
    // La recuperación actualiza access_count y puede reforzar aristas del grafo.
    onSuccess: invalidate,
  })
}

export function useApproveMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: ({ id, grantConsent }: { id: string; grantConsent: boolean }) =>
      api.approveMemory(id, { grant_consent: grantConsent }),
    onSuccess: invalidate,
  })
}

export function useUpdateMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: MemoryUpdate }) => api.updateMemory(id, body),
    onSuccess: invalidate,
  })
}

export function useArchiveMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string | null }) =>
      api.archiveMemory(id, reason),
    onSuccess: invalidate,
  })
}

export function useDeleteMemory() {
  const invalidate = useInvalidateMemories()
  return useMutation({
    mutationFn: (id: string) => api.deleteMemory(id),
    onSuccess: invalidate,
  })
}

// ---------------------------------------------------------------- perfiles

export function useCreateProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: ProfileCreate) => api.createProfile(body),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.profiles }),
  })
}

export function useUpdateProfile() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id: string; body: ProfileUpdate }) => api.updateProfile(id, body),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.profiles }),
  })
}

// ---------------------------------------------------------------- grafo

export type GraphResult = {
  graph: GraphResponse
  isMock: boolean
  isLoading: boolean
  isFetching: boolean
  error: ApiError | null
  refetch: () => void
}

// Igual que GET /graph (Sprint 3): sin include_inactive solo salen los recuerdos activos.
const INACTIVE_STATUSES = new Set(['pending', 'archived', 'expired', 'superseded', 'deleted'])

/** Aplica a los mocks los mismos filtros que GET /graph aplica en el backend. */
function filterMockGraph(filters: GraphFilters): GraphResponse {
  const nodes = mockGraph.nodes.filter(
    (node) =>
      (!filters.profile_id || node.profile_id === filters.profile_id) &&
      (filters.include_inactive || !INACTIVE_STATUSES.has(node.status)),
  )
  const ids = new Set(nodes.map((node) => node.id))
  const edges = mockGraph.edges.filter(
    (edge) =>
      ids.has(edge.source) && ids.has(edge.target) && edge.weight >= (filters.min_weight ?? 0),
  )
  return { nodes, edges }
}

/** GET /graph con el mismo fallback a mocks que useProfiles. */
export function useGraph(filters: GraphFilters): GraphResult {
  const query = useQuery({
    queryKey: queryKeys.graphView(filters),
    queryFn: ({ signal }) => api.graph(filters, signal),
    placeholderData: keepPreviousData,
  })
  const error = query.error instanceof ApiError ? query.error : null
  const backendDown = error?.isNetworkError ?? false

  return {
    graph: query.data ?? (backendDown ? filterMockGraph(filters) : { nodes: [], edges: [] }),
    isMock: query.data === undefined && backendDown,
    isLoading: query.isPending,
    isFetching: query.isFetching,
    error: backendDown ? null : error,
    refetch: () => void query.refetch(),
  }
}

// ---------------------------------------------------------------- eventos, proveedores, benchmark
// Sin mocks: el dataset de demo no trae eventos, proveedores ni resultados.

export function useEvents(filters: EventFilters) {
  return useQuery({
    queryKey: queryKeys.eventList(filters),
    queryFn: ({ signal }) => api.listEvents(filters, signal),
  })
}

export function useProviders() {
  return useQuery({
    queryKey: queryKeys.providers,
    queryFn: ({ signal }) => api.listProviders(signal),
  })
}

export function useTestProvider() {
  return useMutation({ mutationFn: (provider: string | null) => api.testProvider(provider) })
}

export function useRunBenchmark() {
  return useMutation({ mutationFn: (body: BenchmarkRunRequest) => api.runBenchmark(body) })
}
