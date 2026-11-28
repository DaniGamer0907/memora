import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { mockFetch, renderWithProviders, requestBody } from '../../test/utils.tsx'
import ConsentDialog, { type ConsentTarget } from './ConsentDialog.tsx'

const sensitive: ConsentTarget = {
  memoryId: 'mem_1',
  summary: 'El usuario reportó una alergia: penicilina.',
  category: 'allergy',
  profileName: 'Health Context Demo',
  sensitivity: 'health_sensitive',
}

describe('ConsentDialog', () => {
  it('con un dato sensible no deja guardar hasta marcar el consentimiento y lo envía', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch([{ method: 'POST', path: '/memories/mem_1/approve', body: { id: 'mem_1' } }])
    const onApproved = vi.fn()
    const onClose = vi.fn()
    renderWithProviders(<ConsentDialog target={sensitive} onClose={onClose} onApproved={onApproved} />)

    const save = screen.getByRole('button', { name: 'Dar consentimiento y guardar' })
    expect(save).toBeDisabled()

    await user.click(screen.getByRole('checkbox'))
    expect(save).toBeEnabled()
    await user.click(save)

    await waitFor(() => expect(onApproved).toHaveBeenCalledWith('mem_1'))
    expect(requestBody(fetchMock, 'POST', '/memories/mem_1/approve')).toEqual({ grant_consent: true })
    expect(onClose).toHaveBeenCalled()
  })

  it('un dato normal se aprueba sin casilla y sin conceder consentimiento', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch([{ method: 'POST', path: '/memories/mem_2/approve', body: { id: 'mem_2' } }])
    renderWithProviders(
      <ConsentDialog
        target={{ ...sensitive, memoryId: 'mem_2', sensitivity: 'normal' }}
        onClose={() => undefined}
        onApproved={() => undefined}
      />,
    )
    expect(screen.queryByRole('checkbox')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Aprobar y guardar' }))
    await waitFor(() =>
      expect(requestBody(fetchMock, 'POST', '/memories/mem_2/approve')).toEqual({ grant_consent: false }),
    )
  })

  it('muestra el motivo si el backend rechaza la aprobación (403)', async () => {
    const user = userEvent.setup()
    mockFetch([
      {
        method: 'POST',
        path: '/memories/mem_1/approve',
        status: 403,
        body: { detail: 'La categoria allergy es sensible: sin consentimiento explicito sigue pendiente.' },
      },
    ])
    const onApproved = vi.fn()
    renderWithProviders(<ConsentDialog target={sensitive} onClose={() => undefined} onApproved={onApproved} />)
    await user.click(screen.getByRole('checkbox'))
    await user.click(screen.getByRole('button', { name: 'Dar consentimiento y guardar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('sin consentimiento explicito')
    expect(onApproved).not.toHaveBeenCalled()
  })
})
