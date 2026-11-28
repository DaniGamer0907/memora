import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockFetch, renderWithProviders } from '../test/utils.tsx'
import GlobalSearch from './GlobalSearch.tsx'

const profiles = [
  {
    id: 'tutor_agent',
    name: 'Tutor Agent',
    policy: { max_retrieval: 5, allow_shared_scope: false, require_confirmation_for_sensitive: true, synthetic_data_only: false },
    created_at: 'x',
    updated_at: 'x',
  },
]

describe('GlobalSearch', () => {
  it('Enter busca el texto en los recuerdos', async () => {
    const user = userEvent.setup()
    mockFetch([{ path: '/profiles', body: profiles }])
    renderWithProviders(<GlobalSearch />, { route: '/overview' })

    await user.type(screen.getByRole('combobox', { name: 'Búsqueda global' }), 'presupuesto{Enter}')
    expect(screen.getByTestId('location')).toHaveTextContent('/memories?q=presupuesto')
    expect(screen.getByRole('combobox')).toHaveValue('')
  })

  it('las flechas eligen un perfil y llevan a sus recuerdos', async () => {
    const user = userEvent.setup()
    mockFetch([{ path: '/profiles', body: profiles }])
    renderWithProviders(<GlobalSearch />, { route: '/overview' })
    const input = screen.getByRole('combobox', { name: 'Búsqueda global' })

    await user.type(input, 'tutor')
    const options = await screen.findAllByRole('option')
    expect(options.map((o) => o.textContent)).toEqual([
      'Buscar «tutor» en los recuerdosRecuerdos',
      'Recuerdos de Tutor AgentPerfil',
    ])

    await user.keyboard('{ArrowDown}{Enter}')
    expect(screen.getByTestId('location')).toHaveTextContent('/memories?profile=tutor_agent')
  })

  it('Escape cierra la lista sin navegar', async () => {
    const user = userEvent.setup()
    mockFetch([{ path: '/profiles', body: profiles }])
    renderWithProviders(<GlobalSearch />, { route: '/overview' })
    await user.type(screen.getByRole('combobox'), 'memory')
    expect(screen.getByRole('listbox')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(screen.getByTestId('location')).toHaveTextContent('/overview')
  })
})
