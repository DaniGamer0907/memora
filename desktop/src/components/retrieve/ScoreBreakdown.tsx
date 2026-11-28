import type { ScoreComponents } from '../../api/models.ts'
import { formatScore } from '../../lib/memory.ts'

// Orden y nombres de la fórmula de docs/04. Los pesos los aplica el backend;
// aquí solo se muestran los componentes normalizados que devuelve.
const COMPONENTS: { key: keyof ScoreComponents; label: string }[] = [
  { key: 'semantic_similarity', label: 'Similitud semántica' },
  { key: 'lexical_similarity', label: 'Similitud léxica' },
  { key: 'profile_relevance', label: 'Relevancia para el perfil' },
  { key: 'importance', label: 'Importancia' },
  { key: 'confidence', label: 'Confianza' },
  { key: 'recency', label: 'Recencia' },
  { key: 'graph_activation', label: 'Activación del grafo' },
  { key: 'usage_frequency', label: 'Frecuencia de uso' },
]

export default function ScoreBreakdown({ components }: { components: ScoreComponents }) {
  return (
    <dl className="grid gap-x-6 gap-y-1.5 text-xs sm:grid-cols-2">
      {COMPONENTS.map(({ key, label }) => {
        const value = components[key]
        // null = componente no calculado en este modo (p. ej. sin embeddings).
        const missing = value === null || value === undefined
        return (
          <div key={key} className="grid grid-cols-[minmax(0,1fr)_80px_36px] items-center gap-2">
            <dt className="truncate text-muted">{label}</dt>
            <dd className="h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden="true">
              {!missing && (
                <div
                  className="h-full rounded-full bg-accent"
                  style={{ width: `${Math.min(1, Math.max(0, value)) * 100}%` }}
                />
              )}
            </dd>
            <dd className="text-right tabular-nums">{missing ? 'n/d' : formatScore(value)}</dd>
          </div>
        )
      })}
    </dl>
  )
}
