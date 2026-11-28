import { useState } from 'react'
import { useProfiles } from '../api/hooks.ts'
import type { AgentProfile } from '../api/models.ts'
import MockBadge from '../components/MockBadge.tsx'
import PageHeader from '../components/PageHeader.tsx'
import ProfileEditor, { type EditorState } from '../components/profiles/ProfileEditor.tsx'
import { profileColor } from '../lib/colors.ts'
import { primaryButton, secondaryButton } from '../lib/ui.ts'

type CategoryListProps = {
  label: string
  categories: string[] | undefined
  tone: string
}

function CategoryList({ label, categories, tone }: CategoryListProps) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="mt-1.5 flex flex-wrap gap-1.5">
        {categories?.length ? (
          categories.map((category) => (
            <span key={category} className={`rounded-md border px-2 py-0.5 text-xs ${tone}`}>
              {category}
            </span>
          ))
        ) : (
          <span className="text-xs text-muted">Ninguna</span>
        )}
      </dd>
    </div>
  )
}

type ProfileCardProps = {
  profile: AgentProfile
  /** Sin backend no se puede guardar nada: los botones se ocultan. */
  readOnly: boolean
  onEdit: () => void
  onDuplicate: () => void
}

function ProfileCard({ profile, readOnly, onEdit, onDuplicate }: ProfileCardProps) {
  const { policy } = profile
  const retention = Object.entries(policy.retention_days ?? {})

  return (
    <li className="rounded-xl border border-border bg-surface p-5">
      <div className="flex items-center gap-2.5">
        <span
          className="size-3 shrink-0 rounded-full"
          style={{ background: profileColor(profile.id) }}
          aria-hidden="true"
        />
        <h2 className="font-semibold">{profile.name}</h2>
        {policy.synthetic_data_only && (
          <span className="rounded-md border border-border px-2 py-0.5 text-xs text-muted">
            Solo datos sintéticos
          </span>
        )}
      </div>
      <p className="mt-1 font-mono text-xs text-muted">{profile.id}</p>
      {profile.description && <p className="mt-3 text-sm text-muted">{profile.description}</p>}

      <dl className="mt-4 flex flex-col gap-3">
        <CategoryList
          label="Categorías permitidas"
          categories={policy.allow_categories}
          tone="border-ok/40 text-ok"
        />
        <CategoryList
          label="Categorías denegadas"
          categories={policy.deny_categories}
          tone="border-danger/40 text-danger"
        />
        <CategoryList
          label="Requieren consentimiento"
          categories={policy.sensitive_categories_require_consent}
          tone="border-warn/40 text-warn"
        />
      </dl>
      {retention.length > 0 && (
        <div className="mt-3">
          <p className="text-xs text-muted">Retención</p>
          <p className="mt-1 font-mono text-xs">
            {retention.map(([category, days]) => `${category}: ${days === null ? 'sin expiración' : `${days} d`}`).join(' · ')}
          </p>
        </div>
      )}
      <p className="mt-4 border-t border-border pt-3 text-xs text-muted">
        Máx. recuerdos por consulta: {policy.max_retrieval ?? '—'} · Ámbito compartido:{' '}
        {policy.allow_shared_scope ? 'sí' : 'no'} · Confirmar sensibles:{' '}
        {policy.require_confirmation_for_sensitive === false ? 'no' : 'sí'}
      </p>
      {!readOnly && (
        <div className="mt-3 flex gap-2">
          <button type="button" onClick={onEdit} className={`${secondaryButton} py-1.5 text-xs`}>
            Editar
          </button>
          <button type="button" onClick={onDuplicate} className={`${secondaryButton} py-1.5 text-xs`}>
            Duplicar
          </button>
        </div>
      )}
    </li>
  )
}

export default function AgentProfiles() {
  const { profiles, isMock, isLoading, error, refetch } = useProfiles()
  const [editor, setEditor] = useState<EditorState | null>(null)

  return (
    <section>
      <PageHeader
        title="Agent Profiles"
        description="Perfiles de agente y su política de memoria: qué pueden guardar, cuánto tiempo y qué pueden recuperar."
        aside={
          isMock ? (
            <MockBadge />
          ) : (
            <button type="button" onClick={() => setEditor({ mode: 'create' })} className={primaryButton}>
              Nuevo perfil
            </button>
          )
        }
      />

      {isMock && (
        <p className="mb-4 text-sm text-muted">
          El backend no responde: se muestran los perfiles de ejemplo.{' '}
          <button type="button" onClick={refetch} className="cursor-pointer text-accent underline">
            Reintentar
          </button>
        </p>
      )}

      {isLoading && <p className="text-sm text-muted">Cargando perfiles…</p>}

      {error && (
        <p role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-4 py-3 text-sm">
          No se pudieron cargar los perfiles: {error.message}{' '}
          <button type="button" onClick={refetch} className="cursor-pointer underline">
            Reintentar
          </button>
        </p>
      )}

      {!isLoading && !error && profiles.length === 0 && (
        <p className="text-sm text-muted">El backend no tiene perfiles todavía.</p>
      )}

      <ul className="grid gap-4 xl:grid-cols-2">
        {profiles.map((profile) => (
          <ProfileCard
            key={profile.id}
            profile={profile}
            readOnly={isMock}
            onEdit={() => setEditor({ mode: 'edit', profile })}
            onDuplicate={() => setEditor({ mode: 'duplicate', profile })}
          />
        ))}
      </ul>

      <ProfileEditor state={editor} onClose={() => setEditor(null)} />
    </section>
  )
}
