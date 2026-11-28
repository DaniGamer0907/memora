/**
 * ⚠️ PROVISIONAL — escrito a mano en el Sprint 0.
 *
 * Este archivo se sustituye por el generado con `npm run gen:types`
 * (openapi-typescript contra http://127.0.0.1:8765/openapi.json) en cuanto el
 * backend publique su contrato. No lo edites para añadir lógica: es solo contrato.
 *
 * Imita la forma que produce openapi-typescript (`components['schemas'][...]`)
 * para que el resto del código no cambie al regenerar; los alias cómodos viven
 * en `models.ts`. Fuentes: docs/06_DATA_MODEL_AND_API.md y los modelos Pydantic
 * de backend/src/memora/domain/models.py tal como estaban al escribirlo.
 * Solo cubre lo que el frontend usa en el Sprint 0 (health, perfiles, grafo).
 */

export interface components {
  schemas: {
    MemoryStatus: 'pending' | 'active' | 'archived' | 'expired' | 'superseded' | 'deleted'
    MemoryScope: 'profile' | 'shared'
    MemoryKind: 'semantic' | 'episodic' | 'procedural'
    Sensitivity: 'normal' | 'sensitive' | 'health_sensitive'
    ConsentStatus: 'not_required' | 'pending' | 'granted' | 'denied' | 'revoked'

    DatabaseHealth: {
      ok: boolean
      path: string
      schema_version?: number | null
      profiles_count?: number | null
      error?: string | null
    }
    ProviderHealth: {
      configured: string
      is_test_provider: boolean
      chat_model?: string | null
      embedding_model?: string | null
      base_url?: string | null
      has_api_key: boolean
      reachable?: boolean | null
    }
    HealthResponse: {
      status: 'ok' | 'degraded'
      service?: string
      version: string
      time: string
      database: components['schemas']['DatabaseHealth']
      provider: components['schemas']['ProviderHealth']
    }

    ProfilePolicy: {
      allow_categories?: string[]
      deny_categories?: string[]
      sensitive_categories_require_consent?: string[]
      retention_days?: { [category: string]: number | null }
      max_retrieval?: number
      allow_shared_scope?: boolean
      require_confirmation_for_sensitive?: boolean
      synthetic_data_only?: boolean
    }
    AgentProfile: {
      id: string
      name: string
      description?: string | null
      policy: components['schemas']['ProfilePolicy']
      created_at: string
      updated_at: string
    }

    Memory: {
      id: string
      profile_id: string
      scope: components['schemas']['MemoryScope']
      kind: components['schemas']['MemoryKind']
      category: string
      canonical_key?: string | null
      subject?: string | null
      predicate?: string | null
      value?: unknown
      content: string
      importance: number
      confidence: number
      sensitivity: components['schemas']['Sensitivity']
      consent_status: components['schemas']['ConsentStatus']
      source: string
      status: components['schemas']['MemoryStatus']
      created_at: string
      updated_at: string
      last_accessed_at?: string | null
      expires_at?: string | null
      access_count?: number
    }

    GraphNode: {
      id: string
      label: string
      profile_id: string
      scope: components['schemas']['MemoryScope']
      kind: components['schemas']['MemoryKind']
      category: string
      importance: number
      status: components['schemas']['MemoryStatus']
      access_count?: number
    }
    GraphEdge: {
      id: string
      source: string
      target: string
      relation_type: string
      weight: number
      created_at: string
      last_reinforced_at?: string | null
    }
    GraphResponse: {
      nodes: components['schemas']['GraphNode'][]
      edges: components['schemas']['GraphEdge'][]
    }
  }
}
