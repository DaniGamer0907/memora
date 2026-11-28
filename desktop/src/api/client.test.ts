import { describe, expect, it, vi } from 'vitest'
import { mockFetch } from '../test/utils.tsx'
import { api, ApiError, request } from './client.ts'

async function catchError(promise: Promise<unknown>) {
  try {
    await promise
  } catch (error) {
    return error as ApiError
  }
  throw new Error('se esperaba un error')
}

describe('request', () => {
  it('sin respuesta del servidor lanza un error de red', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await catchError(request('/health'))
    expect(error).toBeInstanceOf(ApiError)
    expect(error.isNetworkError).toBe(true)
    expect(error.status).toBeNull()
  })

  it('un 501 se distingue como «no implementado»', async () => {
    mockFetch([{ path: '/graph', status: 501, body: { detail: 'No implementado todavía (previsto en Sprint 3)' } }])
    const error = await catchError(api.graph({}))
    expect(error.isNotImplemented).toBe(true)
    expect(error.message).toBe('No implementado todavía (previsto en Sprint 3)')
  })

  it('un 422 de FastAPI se resume como «campo: mensaje» sin «body»', async () => {
    mockFetch([
      {
        method: 'POST',
        path: '/profiles',
        status: 422,
        body: {
          detail: [
            { loc: ['body', 'policy', 'allow_categories', 0], msg: 'String should match pattern', type: 'x' },
            { loc: ['body', 'name'], msg: 'Field required', type: 'missing' },
          ],
        },
      },
    ])
    const error = await catchError(api.createProfile({ name: '', policy: {} as never }))
    expect(error.status).toBe(422)
    expect(error.message).toBe(
      'policy.allow_categories.0: String should match pattern · name: Field required',
    )
  })

  it('omite los filtros vacíos en la query string', async () => {
    const fetchMock = mockFetch([{ path: '/memories', body: { items: [], total: 0 } }])
    await api.listMemories({ profile_id: 'travel_agent', status: undefined, q: undefined, limit: 5 })
    expect(new URL(String(fetchMock.mock.calls[0][0])).search).toBe('?profile_id=travel_agent&limit=5')
  })

  it('un 204 devuelve undefined sin intentar leer JSON', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })))
    await expect(request('/x')).resolves.toBeUndefined()
  })
})
