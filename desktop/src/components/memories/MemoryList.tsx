import type { AgentProfile, Memory } from '../../api/models.ts'
import { profileColor } from '../../lib/colors.ts'
import { formatDate, formatScore, isSensitive, STATUS_LABEL, STATUS_TONE } from '../../lib/memory.ts'
import { chipClass } from '../../lib/ui.ts'

type MemoryListProps = {
  memories: Memory[]
  profiles: AgentProfile[]
  selectedId: string | null
  onSelect: (memoryId: string) => void
}

export default function MemoryList({ memories, profiles, selectedId, onSelect }: MemoryListProps) {
  const profileName = (id: string) => profiles.find((p) => p.id === id)?.name ?? id

  if (memories.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-border px-6 py-10 text-center text-sm text-muted">
        No hay recuerdos con estos filtros.
      </p>
    )
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-border bg-surface">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-border text-xs text-muted">
          <tr>
            <th scope="col" className="px-4 py-2.5 font-normal">Recuerdo</th>
            <th scope="col" className="px-4 py-2.5 font-normal">Perfil</th>
            <th scope="col" className="px-4 py-2.5 font-normal">Estado</th>
            <th scope="col" className="px-4 py-2.5 text-right font-normal">Importancia</th>
            <th scope="col" className="px-4 py-2.5 font-normal">Actualizado</th>
          </tr>
        </thead>
        <tbody>
          {memories.map((memory) => {
            const selected = memory.id === selectedId
            return (
              <tr
                key={memory.id}
                onClick={() => onSelect(memory.id)}
                aria-selected={selected}
                className={`cursor-pointer border-b border-border last:border-0 ${
                  selected ? 'bg-accent-soft' : 'hover:bg-surface-2'
                }`}
              >
                <td className="max-w-md px-4 py-3">
                  {/* Botón para que la fila sea accesible con teclado. */}
                  <button
                    type="button"
                    onClick={(event) => {
                      event.stopPropagation()
                      onSelect(memory.id)
                    }}
                    className="cursor-pointer text-left"
                  >
                    <span className="line-clamp-2">{memory.content}</span>
                    <span className="mt-0.5 flex items-center gap-2 font-mono text-xs text-muted">
                      {memory.category}
                      {isSensitive(memory.sensitivity) && (
                        <span className={`${chipClass} border-warn/40 font-sans text-warn`}>sensible</span>
                      )}
                    </span>
                  </button>
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="inline-flex items-center gap-2">
                    <span
                      className="size-2.5 rounded-full"
                      style={{ background: profileColor(memory.profile_id) }}
                      aria-hidden="true"
                    />
                    {profileName(memory.profile_id)}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <span className={`${chipClass} ${STATUS_TONE[memory.status]}`}>
                    {STATUS_LABEL[memory.status]}
                  </span>
                </td>
                <td className="px-4 py-3 text-right tabular-nums">{formatScore(memory.importance)}</td>
                <td className="px-4 py-3 whitespace-nowrap text-xs text-muted">
                  {formatDate(memory.updated_at)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
