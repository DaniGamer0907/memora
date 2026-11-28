import type { MemoryEvent } from '../api/models.ts'
import { profileColor } from '../lib/colors.ts'
import { formatDate } from '../lib/memory.ts'

type EventListProps = {
  events: MemoryEvent[]
  profileName: (profileId: string) => string
}

/** Actividad/auditoría de GET /events. Los detalles se muestran tal como llegan. */
export default function EventList({ events, profileName }: EventListProps) {
  if (events.length === 0) {
    return <p className="text-sm text-muted">Todavía no hay eventos registrados.</p>
  }

  return (
    <ol className="flex flex-col">
      {events.map((event) => {
        const details = event.details && Object.keys(event.details).length > 0 ? event.details : null
        return (
          <li key={event.id} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-border py-2.5 text-sm last:border-0">
            <span className="w-36 shrink-0 text-xs text-muted">{formatDate(event.created_at)}</span>
            <span className="font-mono text-xs">{event.event_type}</span>
            {event.profile_id && (
              <span className="inline-flex items-center gap-1.5 text-xs text-muted">
                <span
                  className="size-2 rounded-full"
                  style={{ background: profileColor(event.profile_id) }}
                  aria-hidden="true"
                />
                {profileName(event.profile_id)}
              </span>
            )}
            {(event.memory_ids?.length ?? 0) > 0 && (
              <span className="text-xs text-muted">
                {event.memory_ids?.length} recuerdo{event.memory_ids?.length === 1 ? '' : 's'}
              </span>
            )}
            {details && (
              <span className="basis-full truncate pl-0 font-mono text-xs text-muted sm:pl-39">
                {JSON.stringify(details)}
              </span>
            )}
          </li>
        )
      })}
    </ol>
  )
}
