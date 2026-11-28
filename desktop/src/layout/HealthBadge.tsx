import { API_BASE_URL } from '../api/client.ts'
import { useHealth } from '../api/hooks.ts'
import Icon from './Icon.tsx'

export default function HealthBadge() {
  const health = useHealth()

  let dot = 'bg-warn'
  let label = 'Comprobando backend…'
  let title = API_BASE_URL

  if (health.isSuccess) {
    const degraded = health.data.status !== 'ok'
    dot = degraded ? 'bg-warn' : 'bg-ok'
    label = degraded ? 'Backend conectado (degradado)' : 'Backend conectado'
    title = `${API_BASE_URL} · v${health.data.version} · proveedor: ${health.data.provider?.configured ?? 'desconocido'}`
  } else if (health.isError) {
    dot = 'bg-danger'
    label = 'Backend desconectado'
    title = health.error.message
  }

  return (
    <div
      role="status"
      title={title}
      className="flex shrink-0 items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5 text-sm"
    >
      <span className={`size-2.5 rounded-full ${dot}`} aria-hidden="true" />
      {/* En anchos pequeños solo el punto; el texto queda para lectores de pantalla y en title. */}
      <span className="sr-only sm:not-sr-only">{label}</span>
      {health.isError && (
        <button
          type="button"
          onClick={() => void health.refetch()}
          disabled={health.isFetching}
          className="ml-1 flex cursor-pointer items-center gap-1 rounded-md border border-border px-2 py-0.5 text-xs text-muted hover:bg-surface-2 hover:text-text disabled:cursor-wait disabled:opacity-60"
        >
          <Icon name="retry" className="size-3.5" />
          {health.isFetching ? 'Reintentando…' : 'Reintentar'}
        </button>
      )}
    </div>
  )
}
