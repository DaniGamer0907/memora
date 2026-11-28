import { useMemoryVersions } from '../../api/hooks.ts'
import { formatDate, formatValue } from '../../lib/memory.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'

/** GET /memories/{id}/versions: valor vigente y anteriores (docs/04, actualización). */
export default function MemoryVersions({ memoryId }: { memoryId: string }) {
  const versions = useMemoryVersions(memoryId)

  if (versions.isPending) return <p className="text-xs text-muted">Cargando historial…</p>
  if (versions.error)
    return (
      <ApiErrorNotice
        error={versions.error}
        action="cargar el historial"
        onRetry={() => void versions.refetch()}
      />
    )
  if (versions.data.versions.length === 0)
    return <p className="text-xs text-muted">Sin cambios registrados.</p>

  return (
    <ol className="flex flex-col gap-2">
      {versions.data.versions.map((version) => (
        <li key={version.id} className="rounded-lg border border-border bg-surface-2 px-3 py-2 text-xs">
          <p className="text-muted">{formatDate(version.created_at)}</p>
          <p className="mt-1">
            <span className="text-muted line-through">{formatValue(version.previous_value)}</span>
            <span className="mx-1.5 text-muted" aria-hidden="true">→</span>
            <span className="sr-only">cambió a</span>
            <span>{formatValue(version.new_value)}</span>
          </p>
          {(version.change_reason || version.source) && (
            <p className="mt-1 text-muted">
              {version.change_reason}
              {version.change_reason && version.source && ' · '}
              {version.source && <span className="font-mono">{version.source}</span>}
            </p>
          )}
        </li>
      ))}
    </ol>
  )
}
