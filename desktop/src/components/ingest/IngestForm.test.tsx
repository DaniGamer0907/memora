import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { AgentProfile, IngestResponse } from '../../api/models.ts'
import { mockFetch, renderWithProviders, requestBody } from '../../test/utils.tsx'
import IngestForm from './IngestForm.tsx'

const profile: AgentProfile = {
  id: 'travel_agent',
  name: 'Travel Agent',
  policy: {
    max_retrieval: 5,
    allow_shared_scope: false,
    require_confirmation_for_sensitive: true,
    synthetic_data_only: false,
  },
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

// Forma real devuelta por el backend del Sprint 1 (lo denegado llega sin contenido).
const response: IngestResponse = {
  candidates: [
    {
      canonical_key: 'user.current_city',
      content: 'El usuario vive en Medellín.',
      category: 'destination',
      kind: 'semantic',
      sensitivity: 'normal',
      importance: 0.72,
      confidence: 0.98,
      policy_decision: 'allow',
      reason: "La categoria 'destination' esta permitida por el perfil.",
      memory_id: 'mem_city',
    },
    {
      canonical_key: null,
      content: null,
      category: 'allergy',
      kind: 'semantic',
      importance: 1,
      confidence: 0.98,
      sensitivity: 'health_sensitive',
      policy_decision: 'deny',
      reason: "La categoria 'allergy' no esta permitida por el perfil (denegado por defecto).",
      memory_id: null,
    },
  ],
  stored_ids: ['mem_city'],
  requires_confirmation: [],
  extractor: 'deterministic',
  is_test_extractor: true,
}

describe('IngestForm', () => {
  it('envía el mensaje al perfil elegido y muestra decisión, motivo y extractor', async () => {
    const user = userEvent.setup()
    const fetchMock = mockFetch([{ method: 'POST', path: '/memories/ingest', body: response }])
    renderWithProviders(
      <IngestForm profiles={[profile]} profileId="travel_agent" onProfileChange={() => undefined} backendDown={false} />,
    )

    await user.click(screen.getByRole('button', { name: 'Usar mensaje de demo (ficticio)' }))
    await user.click(screen.getByRole('button', { name: 'Extraer y aplicar política' }))

    const list = await screen.findByRole('region', { name: /Candidatos extraídos \(2\)/ })
    expect(requestBody(fetchMock, 'POST', '/memories/ingest')).toMatchObject({
      profile_id: 'travel_agent',
      source: 'user_message',
      require_approval: false,
    })
    expect(within(list).getByText('El usuario vive en Medellín.')).toBeInTheDocument()
    expect(within(list).getByText('Guardado')).toBeInTheDocument()
    expect(within(list).getByText(/Contenido no devuelto/)).toBeInTheDocument()
    expect(within(list).getByText(/determinista de pruebas, no es IA/)).toBeInTheDocument()
  })

  it('sin perfil o sin texto no deja enviar', () => {
    renderWithProviders(
      <IngestForm profiles={[profile]} profileId="" onProfileChange={() => undefined} backendDown={false} />,
    )
    expect(screen.getByRole('button', { name: 'Extraer y aplicar política' })).toBeDisabled()
  })
})
