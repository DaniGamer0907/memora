import { useMutation } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { API_BASE_URL } from '../api/client.ts'
import { useEvents, useHealth, useProfiles } from '../api/hooks.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import EventList from '../components/EventList.tsx'
import PageHeader from '../components/PageHeader.tsx'
import { exportMemoriesJson } from '../lib/export.ts'
import { secondaryButton } from '../lib/ui.ts'

// Principios de docs/05_PRIVACY_AND_PROFILES.md. Los aplica el backend; aquí solo se recuerdan.
const PRINCIPLES = [
  ['Default deny', 'Si el perfil no permite una categoría, no se guarda ni se recupera.'],
  ['Consentimiento', 'Los datos sensibles no se guardan sin consentimiento explícito.'],
  ['Aislamiento', 'Un perfil no lee recuerdos de otro salvo que estén marcados como compartidos.'],
  ['Minimización', 'Solo se guardan los recuerdos aceptados, no la conversación completa.'],
  ['Local primero', 'Por defecto se usan proveedores locales; los remotos se avisan en Models.'],
  ['Secretos', 'Las API keys se quedan en el backend; nunca llegan a esta interfaz.'],
] as const

function Card({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-border bg-surface p-5 text-sm">
      <h2 className="font-semibold">{title}</h2>
      {description && <p className="mt-1 text-xs text-muted">{description}</p>}
      <div className="mt-3">{children}</div>
    </div>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4 border-b border-border py-1.5 last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="truncate text-right">{children}</dd>
    </div>
  )
}

export default function Settings() {
  const health = useHealth()
  const { profiles } = useProfiles()
  const events = useEvents({ limit: 50 })
  const exportMutation = useMutation({ mutationFn: exportMemoriesJson })
  const db = health.data?.database
  const profileName = (id: string) => profiles.find((p) => p.id === id)?.name ?? id

  return (
    <section className="flex flex-col gap-5">
      <PageHeader
        title="Settings"
        description="Privacidad, almacenamiento local, exportación de recuerdos y registro de actividad."
      />

      <div className="grid gap-5 xl:grid-cols-2">
        <Card title="Almacenamiento" description="Datos locales en SQLite, leídos de /health.">
          <dl>
            <Field label="Backend"><span className="font-mono text-xs">{API_BASE_URL}</span></Field>
            {db ? (
              <>
                <Field label="Estado">
                  <span className={db.ok ? 'text-ok' : 'text-danger'}>{db.ok ? 'OK' : `Error: ${db.error ?? 'desconocido'}`}</span>
                </Field>
                <Field label="Archivo"><span className="font-mono text-xs" title={db.path}>{db.path}</span></Field>
                <Field label="Versión de esquema">{db.schema_version ?? '—'}</Field>
                <Field label="Índice léxico FTS5">{db.fts5 ? 'disponible' : 'no disponible'}</Field>
                <Field label="Perfiles guardados">{db.profiles_count ?? '—'}</Field>
              </>
            ) : (
              <Field label="Estado">
                <span className="text-muted">{health.isPending ? 'Consultando…' : 'Backend sin respuesta'}</span>
              </Field>
            )}
          </dl>
        </Card>

        <Card title="Privacidad" description="Reglas que aplica el motor de memoria (docs/05).">
          <dl className="flex flex-col gap-2">
            {PRINCIPLES.map(([name, text]) => (
              <div key={name}>
                <dt className="font-medium">{name}</dt>
                <dd className="text-xs text-muted">{text}</dd>
              </div>
            ))}
          </dl>
        </Card>

        <Card
          title="Exportar e importar"
          description="La exportación descarga un JSON con los recuerdos tal como los devuelve GET /memories."
        >
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => exportMutation.mutate()}
              disabled={exportMutation.isPending}
              className={secondaryButton}
            >
              {exportMutation.isPending ? 'Exportando…' : 'Exportar recuerdos (JSON)'}
            </button>
            <button type="button" disabled className={secondaryButton} title="No hay endpoint de importación en docs/06">
              Importar (no disponible)
            </button>
          </div>
          {exportMutation.isSuccess && (
            <p className="mt-3 text-xs text-ok">Exportado{exportMutation.data === 1 ? '' : 's'} {exportMutation.data} recuerdo{exportMutation.data === 1 ? '' : 's'}.</p>
          )}
          <div className="mt-3 empty:hidden">
            <ApiErrorNotice error={exportMutation.error} action="exportar los recuerdos" />
          </div>
          <p className="mt-3 text-xs text-muted">
            Importar necesita un endpoint en el backend que todavía no existe en el contrato.
          </p>
        </Card>

        <Card title="Registro de actividad" description="Últimos 50 eventos de auditoría (GET /events).">
          {events.isPending && <p className="text-xs text-muted">Cargando…</p>}
          <ApiErrorNotice error={events.error} action="cargar el registro" onRetry={() => void events.refetch()} />
          {events.data && (
            <div className="max-h-96 overflow-y-auto">
              <EventList events={events.data.items} profileName={profileName} />
            </div>
          )}
        </Card>
      </div>
    </section>
  )
}
