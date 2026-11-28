import { useState, type FormEvent } from 'react'
import { useIngest } from '../../api/hooks.ts'
import type { AgentProfile, MemoryCandidate } from '../../api/models.ts'
import { fieldClass, labelClass, primaryButton, secondaryButton } from '../../lib/ui.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'
import ConsentDialog, { type ConsentTarget } from '../consent/ConsentDialog.tsx'
import ProfileSelect from '../ProfileSelect.tsx'
import CandidateList from './CandidateList.tsx'

// Mensaje sintético de docs/07_DEMO_AND_BENCHMARK.md (usuario ficticio DemoUser).
const DEMO_MESSAGE =
  'Me mudé a Medellín, tengo un presupuesto de 2 millones COP, estudio Ingeniería de Sistemas y tengo alergia a la penicilina.'

type IngestFormProps = {
  profiles: AgentProfile[]
  profileId: string
  onProfileChange: (profileId: string) => void
  /** true si los perfiles son mocks: el backend no responde. */
  backendDown: boolean
}

/** POST /memories/ingest: mensaje → candidatos → política → guardado. */
export default function IngestForm({ profiles, profileId, onProfileChange, backendDown }: IngestFormProps) {
  const [text, setText] = useState('')
  const [requireApproval, setRequireApproval] = useState(false)
  const [approvedIds, setApprovedIds] = useState<Set<string>>(new Set())
  const [consentTarget, setConsentTarget] = useState<ConsentTarget | null>(null)
  const ingest = useIngest()

  const profileName = (id: string) => profiles.find((profile) => profile.id === id)?.name ?? id
  const canSubmit = profileId !== '' && text.trim() !== '' && !ingest.isPending

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!canSubmit) return
    setApprovedIds(new Set())
    ingest.mutate({
      profile_id: profileId,
      text: text.trim(),
      source: 'user_message',
      require_approval: requireApproval,
    })
  }

  const handleReview = (candidate: MemoryCandidate) => {
    if (!candidate.memory_id || !ingest.variables) return
    setConsentTarget({
      memoryId: candidate.memory_id,
      summary: candidate.content ?? '(sin contenido)',
      summary: candidate.content,
      category: candidate.category,
      profileName: profileName(ingest.variables.profile_id),
      sensitivity: candidate.sensitivity,
    })
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5">
        <div>
          <h2 className="font-semibold">Ingresar información</h2>
          <p className="mt-1 text-sm text-muted">
            El backend extrae candidatos y aplica la política del perfil antes de guardar nada.
          </p>
        </div>

        <ProfileSelect
          id="ingest-profile"
          label="Perfil que recibe el mensaje"
          profiles={profiles}
          value={profileId}
          onChange={onProfileChange}
        />

        <div className="flex flex-col gap-1.5">
          <div className="flex items-baseline justify-between">
            <label htmlFor="ingest-text" className={labelClass}>
              Mensaje
            </label>
            <button
              type="button"
              onClick={() => setText(DEMO_MESSAGE)}
              className="cursor-pointer text-xs text-accent underline"
            >
              Usar mensaje de demo (ficticio)
            </button>
          </div>
          <textarea
            id="ingest-text"
            value={text}
            onChange={(event) => setText(event.target.value)}
            rows={6}
            placeholder="Escribe lo que el usuario le dice al agente…"
            className={`${fieldClass} resize-y`}
          />
        </div>

        <label className="flex cursor-pointer items-center gap-2.5 text-sm">
          <input
            type="checkbox"
            checked={requireApproval}
            onChange={(event) => setRequireApproval(event.target.checked)}
            className="size-4 accent-[var(--color-accent)]"
          />
          Pedir aprobación antes de guardar cualquier recuerdo
        </label>

        {backendDown && (
          <p className="text-xs text-warn">
            El backend no responde: la ingesta no funcionará hasta que esté disponible.
          </p>
        )}

        <div className="flex gap-2">
          <button type="submit" disabled={!canSubmit} className={primaryButton}>
            {ingest.isPending ? 'Procesando…' : 'Extraer y aplicar política'}
          </button>
          {(ingest.data || ingest.error) && (
            <button type="button" onClick={() => ingest.reset()} className={secondaryButton}>
              Limpiar resultado
            </button>
          )}
        </div>
      </form>

      <div className="flex flex-col gap-4">
        <ApiErrorNotice error={ingest.error} action="ingestar el mensaje" />
        {ingest.data && (
          <CandidateList result={ingest.data} approvedIds={approvedIds} onReview={handleReview} />
        )}
        {!ingest.data && !ingest.error && (
          <p className="rounded-xl border border-dashed border-border px-6 py-10 text-center text-sm text-muted">
            Aquí aparecerán los candidatos, la decisión de política y el motivo de cada uno.
          </p>
        )}
      </div>

      <ConsentDialog
        target={consentTarget}
        onClose={() => setConsentTarget(null)}
        onApproved={(id) => setApprovedIds((current) => new Set(current).add(id))}
      />
    </div>
  )
}
