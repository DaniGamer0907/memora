import { Link } from 'react-router-dom'
import { useEvents, useHealth, useMemories, useProfiles } from '../api/hooks.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import EventList from '../components/EventList.tsx'
import MockBadge from '../components/MockBadge.tsx'
import PageHeader from '../components/PageHeader.tsx'
import StatTile from '../components/StatTile.tsx'

const SHORTCUTS = [
  { to: '/memories?tab=ingest', label: 'Ingestar un mensaje', hint: 'Extraer candidatos y aplicar la política' },
  { to: '/memories?tab=retrieve', label: 'Consulta libre', hint: 'Elegir perfil y ver qué se recupera y por qué' },
  { to: '/graph', label: 'Ver el grafo', hint: 'Recuerdos, relaciones y pesos' },
  { to: '/benchmarks', label: 'Ejecutar benchmark', hint: 'Genérica vs. por perfil vs. perfil + grafo' },
]

export default function Overview() {
  const health = useHealth()
  const profiles = useProfiles()
  // Solo interesa el total: limit=1 evita traer la lista completa.
  const active = useMemories({ status: 'active', limit: 1 })
  const archived = useMemories({ status: 'archived', limit: 1 })
  const events = useEvents({ limit: 10 })

  const profileName = (id: string) => profiles.profiles.find((p) => p.id === id)?.name ?? id
  const isMock = profiles.isMock || active.isMock
  const db = health.data?.database
  const provider = health.data?.provider

  // Un total solo se muestra si viene del backend; con mocks o error queda n/d.
  const realTotal = (result: typeof active) =>
    result.isMock || result.error || result.isLoading ? null : result.total

  return (
    <section className="flex flex-col gap-6">
      <PageHeader
        title="Overview"
        description="Estado del motor de memoria: perfiles, recuerdos, proveedor y actividad reciente."
        aside={isMock ? <MockBadge /> : undefined}
      />

      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <StatTile
          label="Perfiles de agente"
          value={profiles.isMock || profiles.error || profiles.isLoading ? null : profiles.profiles.length}
          hint={profiles.isMock ? 'Backend sin respuesta' : undefined}
        />
        <StatTile
          label="Recuerdos activos"
          value={realTotal(active)}
          hint={active.error?.isNotImplemented ? 'Endpoint pendiente en el backend' : undefined}
        />
        <StatTile
          label="Recuerdos archivados"
          value={realTotal(archived)}
          hint={archived.error?.isNotImplemented ? 'Endpoint pendiente en el backend' : undefined}
        />
        <StatTile
          label="Base de datos"
          value={db ? (db.ok ? 'OK' : 'Error') : null}
          tone={db ? (db.ok ? 'ok' : 'danger') : 'default'}
          hint={
            db
              ? `Esquema v${db.schema_version ?? '?'} · FTS5 ${db.fts5 ? 'disponible' : 'no disponible'}`
              : 'Backend sin respuesta'
          }
        />
        <StatTile
          label="Proveedor configurado"
          value={provider ? <span className="text-lg">{provider.configured}</span> : null}
          tone={provider?.is_test_provider ? 'warn' : 'default'}
          hint={
            provider
              ? provider.is_test_provider
                ? 'Modo de pruebas determinista (sin LLM)'
                : (provider.chat_model ?? 'Sin modelo de chat')
              : 'Backend sin respuesta'
          }
        />
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="rounded-xl border border-border bg-surface p-5">
          <div className="mb-3 flex items-baseline justify-between">
            <h2 className="font-semibold">Actividad reciente</h2>
            {events.data && <span className="text-xs text-muted">{events.data.total} evento{events.data.total === 1 ? '' : 's'} en total</span>}
          </div>
          {events.isPending && <p className="text-sm text-muted">Cargando actividad…</p>}
          <ApiErrorNotice error={events.error} action="cargar la actividad" onRetry={() => void events.refetch()} />
          {events.data && <EventList events={events.data.items} profileName={profileName} />}
        </div>

        <div className="rounded-xl border border-border bg-surface p-5">
          <h2 className="mb-3 font-semibold">Demo paso a paso</h2>
          <ul className="flex flex-col gap-2">
            {SHORTCUTS.map((shortcut) => (
              <li key={shortcut.to}>
                <Link
                  to={shortcut.to}
                  className="block rounded-lg border border-border px-3 py-2.5 hover:bg-surface-2"
                >
                  <span className="text-sm font-medium">{shortcut.label}</span>
                  <span className="block text-xs text-muted">{shortcut.hint}</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
