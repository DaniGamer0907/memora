import { useState, type FormEvent } from 'react'
import { useRetrieve } from '../../api/hooks.ts'
import type { AgentProfile } from '../../api/models.ts'
import { profileColor } from '../../lib/colors.ts'
import { formatScore, KIND_LABEL } from '../../lib/memory.ts'
import { chipClass, fieldClass, labelClass, primaryButton } from '../../lib/ui.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'
import ProfileSelect from '../ProfileSelect.tsx'
import ScoreBreakdown from './ScoreBreakdown.tsx'

// Consultas de ejemplo de docs/07_DEMO_AND_BENCHMARK.md, por perfil.
const EXAMPLE_QUERIES: Record<string, string> = {
  travel_agent: 'Organiza un viaje con mi presupuesto',
  shopping_agent: 'Sugiere un portátil dentro de mi presupuesto',
  tutor_agent: '¿Qué carrera estudio y cómo debería organizar mi aprendizaje?',
  health_context_demo: '¿Qué alergia indicó DemoUser?',
}

const MODE_LABEL = { hybrid: 'Híbrida', semantic: 'Semántica', lexical: 'Léxica' } as const

type RetrievePlaygroundProps = {
  profiles: AgentProfile[]
  profileId: string
  onProfileChange: (profileId: string) => void
  backendDown: boolean
}

/**
 * Consulta libre (docs/07, «Validación independiente»): el juez elige perfil y
 * escribe cualquier consulta. Los bloqueados solo se cuentan, nunca se muestran.
 */
export default function RetrievePlayground({
  profiles,
  profileId,
  onProfileChange,
  backendDown,
}: RetrievePlaygroundProps) {
  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState('')
  const retrieve = useRetrieve()
  const result = retrieve.data
  const profile = profiles.find((p) => p.id === profileId)
  const example = EXAMPLE_QUERIES[profileId]
  const canSubmit = profileId !== '' && query.trim() !== '' && !retrieve.isPending

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return
    const parsedTopK = Number.parseInt(topK, 10)
    retrieve.mutate({
      profile_id: profileId,
      query: query.trim(),
      top_k: Number.isFinite(parsedTopK) ? parsedTopK : null,
    })
  }

  const queriedProfileId = retrieve.variables?.profile_id

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5">
        <div>
          <h2 className="font-semibold">Consulta libre</h2>
          <p className="mt-1 text-sm text-muted">
            Elige el perfil que recibe la consulta. El backend aplica primero los filtros de perfil,
            consentimiento, estado y vigencia, y después ordena.
          </p>
        </div>

        <ProfileSelect
          id="retrieve-profile"
          label="Perfil que consulta"
          profiles={profiles}
          value={profileId}
          onChange={onProfileChange}
        />

        <div className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between gap-2">
            <label htmlFor="retrieve-query" className={labelClass}>
              Consulta
            </label>
            {example && (
              <button
                type="button"
                onClick={() => setQuery(example)}
                className="cursor-pointer text-xs text-accent underline"
              >
                Usar consulta de ejemplo
              </button>
            )}
          </div>
          <textarea
            id="retrieve-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            rows={3}
            placeholder="Escribe cualquier consulta…"
            className={`${fieldClass} resize-y`}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="retrieve-topk" className={labelClass}>
            Top-k (vacío = máximo del perfil{profile?.policy.max_retrieval ? `: ${profile.policy.max_retrieval}` : ''})
          </label>
          <input
            id="retrieve-topk"
            type="number"
            min={1}
            max={50}
            value={topK}
            onChange={(event) => setTopK(event.target.value)}
            className={`${fieldClass} w-28`}
          />
        </div>

        {backendDown && (
          <p className="text-xs text-warn">
            El backend no responde: la recuperación no funcionará hasta que esté disponible.
          </p>
        )}

        <button type="submit" disabled={!canSubmit} className={primaryButton}>
          {retrieve.isPending ? 'Recuperando…' : 'Recuperar recuerdos'}
        </button>
      </form>

      <div className="flex flex-col gap-4">
        <ApiErrorNotice error={retrieve.error} action="recuperar recuerdos" />

        {!result && !retrieve.error && (
          <p className="rounded-xl border border-dashed border-border px-6 py-10 text-center text-sm text-muted">
            Aquí aparecerán los recuerdos recuperados con su score, el desglose y el motivo.
          </p>
        )}

        {result && (
          <>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-border bg-surface px-4 py-3 text-sm">
              {queriedProfileId && (
                <span className="inline-flex items-center gap-2">
                  <span
                    className="size-2.5 rounded-full"
                    style={{ background: profileColor(queriedProfileId) }}
                    aria-hidden="true"
                  />
                  {profiles.find((p) => p.id === queriedProfileId)?.name ?? queriedProfileId}
                </span>
              )}
              <span className="text-muted">
                Modo: <span className="text-text">{MODE_LABEL[result.retrieval_mode]}</span>
              </span>
              <span className="text-muted">
                Recuperados: <span className="text-text">{result.memories.length}</span>
              </span>
              <span className="text-muted">
                Bloqueados: <span className="text-text">{result.blocked_count ?? 0}</span>
              </span>
            </div>

            {(result.exclusions?.length ?? 0) > 0 && (
              <div className="rounded-xl border border-border bg-surface px-4 py-3 text-sm">
                <p className="font-medium">Excluidos por los filtros</p>
                <p className="text-xs text-muted">Solo se muestra el motivo y la cantidad, nunca el contenido.</p>
                <ul className="mt-2 flex flex-col gap-1">
                  {result.exclusions?.map((exclusion) => (
                    <li key={exclusion.reason} className="flex justify-between gap-4 text-xs">
                      <span>{exclusion.reason}</span>
                      <span className="tabular-nums text-muted">{exclusion.count}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {result.memories.length === 0 && (
              <p className="rounded-xl border border-dashed border-border px-6 py-8 text-center text-sm text-muted">
                Ningún recuerdo permitido para este perfil coincide con la consulta.
              </p>
            )}

            <ol className="flex flex-col gap-3">
              {result.memories.map((item, index) => (
                <li key={item.memory.id} className="rounded-xl border border-border bg-surface p-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs text-muted">#{index + 1}</span>
                    <span className="font-mono text-xs text-muted">{item.memory.category}</span>
                    <span className="text-xs text-muted">· {KIND_LABEL[item.memory.kind]}</span>
                    <span className={`${chipClass} ml-auto border-accent/40 text-accent tabular-nums`}>
                      score {formatScore(item.score)}
                    </span>
                  </div>
                  <p className="mt-2">{item.memory.content}</p>
                  <p className="mt-2 text-xs text-muted">
                    <span className="text-text">Por qué:</span> {item.reason}
                  </p>
                  <div className="mt-3 border-t border-border pt-3">
                    <ScoreBreakdown components={item.score_components} />
                  </div>
                </li>
              ))}
            </ol>

            {result.context_text && (
              <details className="rounded-xl border border-border bg-surface px-4 py-3 text-sm">
                <summary className="cursor-pointer font-medium">Contexto para el agente</summary>
                <pre className="mt-2 whitespace-pre-wrap font-mono text-xs text-muted">{result.context_text}</pre>
              </details>
            )}
          </>
        )}
      </div>
    </div>
  )
}
