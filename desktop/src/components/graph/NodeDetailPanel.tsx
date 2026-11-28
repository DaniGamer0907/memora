import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import type { GraphEdge, GraphNode, Memory } from '../../api/models.ts'
import { profileColor } from '../../lib/colors.ts'
import { formatDate, formatScore, KIND_LABEL, STATUS_LABEL } from '../../lib/memory.ts'

type NodeDetailPanelProps = {
  node: GraphNode | null
  /** Recuerdo completo, si la fuente de datos lo tiene. */
  memory: Memory | undefined
  nodes: GraphNode[]
  edges: GraphEdge[]
  profileName: (profileId: string) => string
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border py-2 last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  )
}

// Detalle de solo lectura; editar, archivar e historial viven en Memory Explorer.
export default function NodeDetailPanel({
  node,
  memory,
  nodes,
  edges,
  profileName,
}: NodeDetailPanelProps) {
  if (!node) {
    return (
      <aside className="rounded-xl border border-border bg-surface p-5 text-sm text-muted">
        Selecciona un nodo para ver el recuerdo y sus relaciones.
      </aside>
    )
  }

  const related = edges
    .filter((edge) => edge.source === node.id || edge.target === node.id)
    .map((edge) => ({
      edge,
      other: nodes.find((n) => n.id === (edge.source === node.id ? edge.target : edge.source)),
    }))

  return (
    <aside className="rounded-xl border border-border bg-surface p-5 text-sm">
      <p className="text-xs text-muted">Recuerdo seleccionado</p>
      <h2 className="mt-1 text-lg font-semibold">{node.label}</h2>
      {memory && memory.content !== node.label && <p className="mt-2 text-muted">{memory.content}</p>}

      <dl className="mt-4">
        <Row label="Perfil">
          <span className="inline-flex items-center gap-2">
            <span
              className="size-2.5 rounded-full"
              style={{ background: profileColor(node.profile_id) }}
            />
            {profileName(node.profile_id)}
          </span>
        </Row>
        <Row label="Categoría">{node.category}</Row>
        <Row label="Tipo">{KIND_LABEL[node.kind]}</Row>
        <Row label="Estado">{STATUS_LABEL[node.status]}</Row>
        <Row label="Importancia">{formatScore(node.importance)}</Row>
        <Row label="Accesos">{node.access_count ?? 0}</Row>
        {memory && <Row label="Confianza">{formatScore(memory.confidence)}</Row>}
        {memory && <Row label="Consentimiento">{memory.consent_status}</Row>}
        {memory && <Row label="Actualizado">{formatDate(memory.updated_at)}</Row>}
        {memory && <Row label="Último acceso">{formatDate(memory.last_accessed_at)}</Row>}
        {memory && <Row label="Vigente hasta">{memory.expires_at ? formatDate(memory.expires_at) : 'sin expiración'}</Row>}
      </dl>

      <Link
        to={`/memories?memory=${encodeURIComponent(node.id)}`}
        className="mt-4 inline-block text-xs text-accent underline"
      >
        Abrir en Memory Explorer (editar, archivar, historial)
      </Link>

      <h3 className="mt-5 mb-2 font-medium">Relaciones ({related.length})</h3>
      {related.length === 0 ? (
        <p className="text-muted">Sin relaciones con otros recuerdos.</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {related.map(({ edge, other }) => (
            <li
              key={edge.id}
              className="flex items-center justify-between gap-3 rounded-lg border border-border px-3 py-2"
            >
              <span>
                {other?.label ?? 'Recuerdo no visible'}
                <span className="ml-2 text-xs text-muted">{edge.relation_type}</span>
              </span>
              <span className="tabular-nums text-muted">peso {formatScore(edge.weight)}</span>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
