/**
 * ⚠️ PROVISIONAL — escrito a mano a partir de backend/src/memora/domain/models.py.
 *
 * Este archivo se sustituye por el generado con `npm run gen:types`
 * (openapi-typescript contra http://127.0.0.1:8765/openapi.json) en cuanto el
 * backend publique su contrato. No lo edites para añadir lógica: es solo contrato.
 *
 * Imita la forma que produce openapi-typescript (`components['schemas'][...]`)
 * para que el resto del código no cambie al regenerar; los alias cómodos viven
 * en `models.ts`. Fuentes: docs/06_DATA_MODEL_AND_API.md y los modelos Pydantic
 * de backend/src/memora/domain/models.py tal como estaban al escribirlo.
 * Cubre todos los endpoints de docs/06. Los schemas se copiaron de
 * backend/src/memora/domain/models.py (commit 8fe1595).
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
      fts5?: boolean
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

    PolicyDecision: 'allow' | 'deny' | 'require_consent' | 'require_approval'
    RetrievalMode: 'hybrid' | 'semantic' | 'lexical'

    MemoryListResponse: {
      items: components['schemas']['Memory'][]
      total: number
    }
    MemoryUpdate: {
      content?: string | null
      value?: unknown
      category?: string | null
      scope?: components['schemas']['MemoryScope'] | null
      importance?: number | null
      confidence?: number | null
      expires_at?: string | null
      change_reason?: string | null
    }
    IngestRequest: {
      profile_id: string
      text: string
      source?: string
      require_approval?: boolean
    }
    MemoryCandidate: {
      canonical_key?: string | null
      content: string
      category: string
      kind?: components['schemas']['MemoryKind']
      subject?: string | null
      predicate?: string | null
      value?: unknown
      importance: number
      confidence: number
      sensitivity?: components['schemas']['Sensitivity']
      policy_decision: components['schemas']['PolicyDecision']
      reason: string
      memory_id?: string | null
    }
    IngestResponse: {
      candidates: components['schemas']['MemoryCandidate'][]
      stored_ids?: string[]
      requires_confirmation?: string[]
    }
    ApproveRequest: {
      grant_consent?: boolean
    }
    ArchiveRequest: {
      reason?: string | null
    }
    DeleteResponse: {
      id: string
      deleted?: boolean
    }
    RetrieveRequest: {
      profile_id: string
      query: string
      top_k?: number | null
    }
    ScoreComponents: {
      semantic_similarity?: number | null
      lexical_similarity?: number | null
      profile_relevance?: number
      importance?: number
      confidence?: number
      recency?: number
      graph_activation?: number
    }
    RetrievedMemory: {
      memory: components['schemas']['Memory']
      score: number
      score_components: components['schemas']['ScoreComponents']
      reason: string
    }
    ExclusionSummary: {
      reason: string
      count: number
    }
    RetrieveResponse: {
      memories: components['schemas']['RetrievedMemory'][]
      retrieval_mode: components['schemas']['RetrievalMode']
      blocked_count?: number
      exclusions?: components['schemas']['ExclusionSummary'][]
      context_text?: string | null
    }
    MemoryVersion: {
      id: string
      memory_id: string
      previous_value?: unknown
      new_value?: unknown
      change_reason?: string | null
      source?: string | null
      created_at: string
    }
    MemoryVersionsResponse: {
      memory_id: string
      versions: components['schemas']['MemoryVersion'][]
    }

    ProfileCreate: {
      name: string
      description?: string | null
      policy: components['schemas']['ProfilePolicy']
    }
    ProfileUpdate: {
      name?: string | null
      description?: string | null
      policy?: components['schemas']['ProfilePolicy'] | null
    }

    MemoryEvent: {
      id: string
      profile_id?: string | null
      event_type: string
      memory_ids?: string[]
      details?: { [key: string]: unknown }
      created_at: string
    }
    EventListResponse: {
      items: components['schemas']['MemoryEvent'][]
      total: number
    }

    ProviderInfo: {
      name: string
      kind: 'test' | 'local' | 'remote'
      active: boolean
      configured: boolean
      base_url?: string | null
      chat_model?: string | null
      embedding_model?: string | null
      has_api_key?: boolean
    }
    ProvidersResponse: {
      active: string
      providers: components['schemas']['ProviderInfo'][]
    }
    ProviderTestRequest: {
      provider?: string | null
    }
    ProviderTestResponse: {
      provider: string
      ok: boolean
      latency_ms?: number | null
      detail: string
      available_models?: string[]
    }

    BenchmarkStrategy: 'A' | 'B' | 'C'
    BenchmarkRunRequest: {
      strategies?: components['schemas']['BenchmarkStrategy'][]
      top_k?: number
    }
    BenchmarkStrategyResult: {
      strategy: components['schemas']['BenchmarkStrategy']
      description: string
      precision_at_k: number
      recall_at_k: number
      irrelevant_rate: number
      update_accuracy: number
      persistence: number
      latency_ms_avg: number
      queries: number
    }
    BenchmarkRunResponse: {
      run_id: string
      created_at: string
      dataset_name: string
      dataset_size: number
      provider: string
      hardware?: { [key: string]: unknown }
      top_k: number
      results: components['schemas']['BenchmarkStrategyResult'][]
      output_files?: string[]
    }
  }
}
