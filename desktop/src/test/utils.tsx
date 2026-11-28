import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import LocationProbe from './LocationProbe.tsx'

export function renderWithProviders(ui: ReactElement, { route = '/' } = {}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[route]}>
        {ui}
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

type Route = {
  method?: string
  path: string
  status?: number
  body: unknown
}

/**
 * Sustituye `fetch` por respuestas fijas según método y ruta. Devuelve el mock
 * para inspeccionar las peticiones. Ruta no prevista → error de red.
 */
export function mockFetch(routes: Route[]) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const method = init?.method ?? 'GET'
    const route = routes.find((r) => (r.method ?? 'GET') === method && r.path === url.pathname)
    if (!route) throw new TypeError(`fetch no previsto en el test: ${method} ${url.pathname}`)
    return new Response(JSON.stringify(route.body), {
      status: route.status ?? 200,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Cuerpo JSON de la n-ésima llamada a fetch con ese método y ruta. */
export function requestBody(fetchMock: ReturnType<typeof mockFetch>, method: string, path: string) {
  const call = fetchMock.mock.calls.find(
    ([input, init]) => (init?.method ?? 'GET') === method && new URL(String(input)).pathname === path,
  )
  return call?.[1]?.body ? JSON.parse(String(call[1].body)) : undefined
}
