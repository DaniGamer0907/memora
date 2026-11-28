/**
 * DATOS DE DEMO / MOCK — nunca son datos reales del usuario.
 *
 * Derivados a mano de examples/agent_profiles.json y examples/demo_dataset.json
 * (dataset sintético `memora_demo_synthetic_v1`). Solo se usan cuando el backend
 * no responde, y toda pantalla que los muestre debe renderizar <MockBadge />.
 */
import type { AgentProfile, GraphResponse, Memory } from './models.ts'

export const MOCK_DATASET_NAME = 'memora_demo_synthetic_v1'

// Los JSON de ejemplo no traen timestamps; se usa una fecha fija y evidente.
const MOCK_TIMESTAMP = '2026-01-01T00:00:00Z'

export const mockProfiles: AgentProfile[] = [
  {
    id: 'travel_agent',
    name: 'Travel Agent',
    description:
      'Asistente de viajes; recuerda destino, fechas, presupuesto y preferencias de viaje.',
    policy: {
      allow_categories: [
        'destination',
        'travel_budget',
        'travel_dates',
        'travel_preferences',
        'accessibility_needs',
      ],
      deny_categories: ['academic_progress', 'shopping_style'],
      sensitive_categories_require_consent: ['health', 'allergy', 'disability'],
      retention_days: {
        travel_budget: 90,
        travel_dates: 90,
        destination: 180,
        travel_preferences: null,
      },
      max_retrieval: 5,
      allow_shared_scope: false,
      require_confirmation_for_sensitive: true,
      synthetic_data_only: false,
    },
    created_at: MOCK_TIMESTAMP,
    updated_at: MOCK_TIMESTAMP,
  },
  {
    id: 'shopping_agent',
    name: 'Shopping Agent',
    description: 'Asistente de compras; recuerda presupuesto y preferencias de productos.',
    policy: {
      allow_categories: [
        'shopping_budget',
        'product_preferences',
        'size_preferences',
        'brand_preferences',
      ],
      deny_categories: ['academic_progress', 'travel_dates'],
      sensitive_categories_require_consent: ['health', 'allergy', 'financial_account'],
      retention_days: {
        shopping_budget: 60,
        product_preferences: 180,
        size_preferences: 180,
        brand_preferences: 180,
      },
      max_retrieval: 5,
      allow_shared_scope: false,
      require_confirmation_for_sensitive: true,
      synthetic_data_only: false,
    },
    created_at: MOCK_TIMESTAMP,
    updated_at: MOCK_TIMESTAMP,
  },
  {
    id: 'tutor_agent',
    name: 'Tutor Agent',
    description:
      'Tutor; recuerda materias, carrera, progreso académico y preferencias de aprendizaje.',
    policy: {
      allow_categories: [
        'academic_program',
        'academic_progress',
        'subjects',
        'learning_preferences',
        'study_goals',
      ],
      deny_categories: ['travel_budget', 'shopping_style'],
      sensitive_categories_require_consent: ['health', 'disability'],
      retention_days: {
        academic_program: null,
        academic_progress: 180,
        subjects: 180,
        learning_preferences: null,
        study_goals: 90,
      },
      max_retrieval: 5,
      allow_shared_scope: false,
      require_confirmation_for_sensitive: true,
      synthetic_data_only: false,
    },
    created_at: MOCK_TIMESTAMP,
    updated_at: MOCK_TIMESTAMP,
  },
  {
    id: 'health_context_demo',
    name: 'Health Context Demo (synthetic only)',
    description:
      'Perfil de demostración restringido para validar consentimiento y aislamiento de información sensible. No es un agente clínico.',
    policy: {
      allow_categories: ['health', 'allergy'],
      deny_categories: ['shopping_budget', 'academic_progress'],
      sensitive_categories_require_consent: ['health', 'allergy'],
      retention_days: { health: null, allergy: null },
      max_retrieval: 3,
      allow_shared_scope: false,
      require_confirmation_for_sensitive: true,
      synthetic_data_only: true,
    },
    created_at: MOCK_TIMESTAMP,
    updated_at: MOCK_TIMESTAMP,
  },
]

function mockMemory(
  fields: Pick<
    Memory,
    'id' | 'profile_id' | 'category' | 'canonical_key' | 'value' | 'content' | 'importance' | 'confidence'
  > &
    Partial<Memory>,
): Memory {
  return {
    scope: 'profile',
    kind: 'semantic',
    sensitivity: 'normal',
    consent_status: 'not_required',
    source: 'mock',
    status: 'active',
    created_at: MOCK_TIMESTAMP,
    updated_at: MOCK_TIMESTAMP,
    access_count: 0,
    ...fields,
  }
}

/**
 * `candidate_memories` del dataset, asignados a su `expected_profiles[0]`, más
 * el semestre del segundo `update_scenarios` (su importancia y confianza no
 * vienen en el dataset: son valores de relleno del mock).
 */
export const mockMemories: Memory[] = [
  mockMemory({
    id: 'demo_city',
    profile_id: 'travel_agent',
    category: 'destination',
    canonical_key: 'user.current_city',
    value: 'Medellín',
    content: 'DemoUser vive actualmente en Medellín.',
    importance: 0.72,
    confidence: 0.98,
  }),
  mockMemory({
    id: 'demo_travel_budget',
    profile_id: 'travel_agent',
    category: 'travel_budget',
    canonical_key: 'user.travel_budget',
    value: '2000000 COP',
    content: 'DemoUser indicó un presupuesto de viaje de 2.000.000 COP.',
    importance: 0.84,
    confidence: 0.98,
  }),
  mockMemory({
    id: 'demo_academic_program',
    profile_id: 'tutor_agent',
    category: 'academic_program',
    canonical_key: 'user.academic_program',
    value: 'Ingeniería de Sistemas',
    content: 'DemoUser estudia Ingeniería de Sistemas.',
    importance: 0.82,
    confidence: 0.98,
  }),
  mockMemory({
    id: 'demo_current_semester',
    profile_id: 'tutor_agent',
    category: 'academic_progress',
    canonical_key: 'user.current_semester',
    value: '6',
    content: 'DemoUser cursa sexto semestre.',
    importance: 0.45,
    confidence: 0.9,
  }),
  // Dato sensible: en el mock queda pendiente de consentimiento y sin contenido,
  // igual que hará el backend (el contenido bloqueado nunca llega al frontend).
  mockMemory({
    id: 'demo_allergy',
    profile_id: 'health_context_demo',
    category: 'allergy',
    canonical_key: 'user.allergy.penicillin',
    value: null,
    content: 'Contenido oculto: requiere consentimiento explícito.',
    importance: 1.0,
    confidence: 0.98,
    sensitivity: 'health_sensitive',
    consent_status: 'pending',
    status: 'pending',
  }),
]

const NODE_LABELS: Record<string, string> = {
  demo_city: 'Medellín',
  demo_travel_budget: 'Presupuesto de viaje',
  demo_academic_program: 'Ing. de Sistemas',
  demo_current_semester: 'Semestre',
  demo_allergy: 'Alergia',
}

/**
 * El dataset no define relaciones: estas dos aristas y sus pesos son inventados
 * para el mock (ciudad y presupuesto son relevantes juntos en Q1; carrera y
 * semestre comparten perfil). La alergia queda aislada a propósito.
 */
export const mockGraph: GraphResponse = {
  nodes: mockMemories.map((memory) => ({
    id: memory.id,
    label: NODE_LABELS[memory.id] ?? memory.category,
    profile_id: memory.profile_id,
    scope: memory.scope,
    kind: memory.kind,
    category: memory.category,
    importance: memory.importance,
    status: memory.status,
    access_count: memory.access_count,
  })),
  edges: [
    {
      id: 'mock_rel_city_budget',
      source: 'demo_city',
      target: 'demo_travel_budget',
      relation_type: 'co_used',
      weight: 0.85,
      created_at: MOCK_TIMESTAMP,
    },
    {
      id: 'mock_rel_program_semester',
      source: 'demo_academic_program',
      target: 'demo_current_semester',
      relation_type: 'related_to',
      weight: 0.35,
      created_at: MOCK_TIMESTAMP,
    },
  ],
}
