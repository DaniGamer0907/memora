import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from './client.ts'
import { mockProfiles } from './mocks.ts'
import type { AgentProfile } from './models.ts'

export const queryKeys = {
  health: ['health'] as const,
  profiles: ['profiles'] as const,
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
