import { MOCK_DATASET_NAME } from '../api/mocks.ts'

// Obligatorio en cualquier vista que pinte datos de mocks.ts (docs/02: no
// presentar datos de ejemplo como datos reales).
export default function MockBadge() {
  return (
    <span
      title={`Dataset sintético ${MOCK_DATASET_NAME}. No son datos del backend.`}
      className="inline-flex items-center gap-1.5 rounded-full border border-warn/50 bg-warn/10 px-2.5 py-0.5 text-xs font-medium text-warn"
    >
      <span className="size-1.5 rounded-full bg-warn" aria-hidden="true" />
      Datos de demo / mock
    </span>
  )
}
