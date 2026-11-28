import type { IngestResponse, MemoryCandidate } from '../../api/models.ts'
import {
  DECISION_LABEL,
  DECISION_TONE,
  formatScore,
  formatValue,
  isSensitive,
  KIND_LABEL,
  SENSITIVITY_LABEL,
} from '../../lib/memory.ts'
import { chipClass, secondaryButton } from '../../lib/ui.ts'

type CandidateListProps = {
  result: IngestResponse
  approvedIds: Set<string>
  onReview: (candidate: MemoryCandidate) => void
}

function candidateState(candidate: MemoryCandidate, result: IngestResponse, approvedIds: Set<string>) {
  const id = candidate.memory_id
  if (!id) return { label: 'No guardado', tone: 'text-muted', pending: false }
  if (approvedIds.has(id)) return { label: 'Aprobado y guardado', tone: 'text-ok', pending: false }
  if (result.requires_confirmation?.includes(id))
    return { label: 'Pendiente de confirmación', tone: 'text-warn', pending: true }
  if (result.stored_ids?.includes(id)) return { label: 'Guardado', tone: 'text-ok', pending: false }
  return { label: 'Creado', tone: 'text-muted', pending: false }
}

/** Candidatos extraídos y la decisión de política de cada uno (docs/07, paso 3). */
export default function CandidateList({ result, approvedIds, onReview }: CandidateListProps) {
  const pendingCount =
    result.requires_confirmation?.filter((id) => !approvedIds.has(id)).length ?? 0

  return (
    <section aria-labelledby="candidates-title" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="candidates-title" className="font-semibold">
          Candidatos extraídos ({result.candidates.length})
        </h3>
        <p className="text-xs text-muted">
          Guardados: {result.stored_ids?.length ?? 0} · Pendientes: {pendingCount}
          {result.extractor && (
            <>
              {' '}· Extractor: <span className="font-mono">{result.extractor}</span>
              {result.is_test_extractor && ' (determinista de pruebas, no es IA)'}
            </>
          )}
        </p>
      </div>

      {result.candidates.length === 0 && (
        <p className="rounded-lg border border-dashed border-border px-4 py-6 text-center text-sm text-muted">
          El extractor no encontró candidatos en este mensaje.
        </p>
      )}

      <ul className="flex flex-col gap-3">
        {result.candidates.map((candidate, index) => {
          const state = candidateState(candidate, result, approvedIds)
          return (
            <li
              key={candidate.memory_id ?? `${candidate.canonical_key ?? candidate.category}-${index}`}
              className="rounded-xl border border-border bg-surface p-4 text-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className={`${chipClass} ${DECISION_TONE[candidate.policy_decision]}`}>
                  {DECISION_LABEL[candidate.policy_decision]}
                </span>
                <span className="font-mono text-xs text-muted">{candidate.category}</span>
                {candidate.kind && (
                  <span className="text-xs text-muted">· {KIND_LABEL[candidate.kind]}</span>
                )}
                {isSensitive(candidate.sensitivity) && candidate.sensitivity && (
                  <span className={`${chipClass} border-warn/40 text-warn`}>
                    {SENSITIVITY_LABEL[candidate.sensitivity]}
                  </span>
                )}
                <span className={`ml-auto text-xs ${state.tone}`}>{state.label}</span>
              </div>

              {candidate.content ? (
                <p className="mt-2">{candidate.content}</p>
              ) : (
                <p className="mt-2 text-xs text-muted">
                  Contenido no devuelto: de lo denegado solo se informa categoría, decisión y motivo.
                </p>
              )}
              <p className="mt-2">{candidate.content}</p>

              <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs text-muted sm:grid-cols-4">
                <div>
                  <dt className="inline">Clave: </dt>
                  <dd className="inline font-mono text-text">{candidate.canonical_key ?? '—'}</dd>
                </div>
                <div>
                  <dt className="inline">Valor: </dt>
                  <dd className="inline text-text">{formatValue(candidate.value)}</dd>
                </div>
                <div>
                  <dt className="inline">Importancia: </dt>
                  <dd className="inline text-text">{formatScore(candidate.importance)}</dd>
                </div>
                <div>
                  <dt className="inline">Confianza: </dt>
                  <dd className="inline text-text">{formatScore(candidate.confidence)}</dd>
                </div>
              </dl>

              <p className="mt-2 border-t border-border pt-2 text-xs text-muted">
                <span className="text-text">Motivo:</span> {candidate.reason}
              </p>

              {state.pending && (
                <button
                  type="button"
                  onClick={() => onReview(candidate)}
                  className={`${secondaryButton} mt-3`}
                >
                  {isSensitive(candidate.sensitivity) ? 'Revisar consentimiento' : 'Revisar y aprobar'}
                </button>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
