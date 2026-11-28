import { Background, Controls, ReactFlow, type EdgeTypes, type NodeTypes } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo, useState } from 'react'
import type { GraphFilters } from '../api/client.ts'
import { useGraph, useMemories, useProfiles } from '../api/hooks.ts'
import type { MemoryStatus } from '../api/models.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import Legend from '../components/graph/Legend.tsx'
import MemoryNode, { type MemoryFlowNode } from '../components/graph/MemoryNode.tsx'
import NodeDetailPanel from '../components/graph/NodeDetailPanel.tsx'
import WeightedEdge, { type WeightedFlowEdge } from '../components/graph/WeightedEdge.tsx'
import MockBadge from '../components/MockBadge.tsx'
import PageHeader from '../components/PageHeader.tsx'
import ProfileSelect from '../components/ProfileSelect.tsx'
import { clusteredLayout, nodeDiameter } from '../lib/graph.ts'
import { STATUS_LABEL } from '../lib/memory.ts'
import { fieldClass, labelClass } from '../lib/ui.ts'

const nodeTypes: NodeTypes = { memory: MemoryNode }
const edgeTypes: EdgeTypes = { weighted: WeightedEdge }

export default function MemoryGraph() {
  const { profiles } = useProfiles()
  const [profileId, setProfileId] = useState('')
  const [includeInactive, setIncludeInactive] = useState(false)
  const [minWeight, setMinWeight] = useState(0)
  const [category, setCategory] = useState('')
  const [status, setStatus] = useState<MemoryStatus | ''>('')
  const [selectedId, setSelectedId] = useState<string | null>(null)

  // Perfil, inactivos y peso mínimo los filtra el backend (GET /graph).
  const filters: GraphFilters = {
    profile_id: profileId || undefined,
    include_inactive: includeInactive || undefined,
    min_weight: minWeight > 0 ? minWeight : undefined,
  }
  const result = useGraph(filters)
  // Contenido completo del recuerdo para el panel de detalle (misma fuente: backend o mocks).
  const memories = useMemories({ profile_id: profileId || undefined, limit: 200 })

  // Categoría y estado se filtran en la vista sobre lo que devolvió el backend.
  const graph = useMemo(() => {
    const nodes = result.graph.nodes.filter(
      (node) => (!category || node.category === category) && (!status || node.status === status),
    )
    const ids = new Set(nodes.map((node) => node.id))
    const edges = result.graph.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target))
    return { nodes, edges }
  }, [result.graph, category, status])

  const categories = useMemo(
    () => [...new Set(result.graph.nodes.map((node) => node.category))].sort(),
    [result.graph.nodes],
  )
  const statuses = useMemo(
    () => [...new Set(result.graph.nodes.map((node) => node.status))],
    [result.graph.nodes],
  )

  const nodes = useMemo<MemoryFlowNode[]>(() => {
    const positions = clusteredLayout(graph.nodes)
    return graph.nodes.map((memory) => {
      const size = nodeDiameter(memory.importance)
      const center = positions.get(memory.id) ?? { x: 0, y: 0 }
      return {
        id: memory.id,
        type: 'memory',
        // circularLayout da centros; React Flow posiciona por la esquina superior izquierda.
        position: { x: center.x - size / 2, y: center.y - size / 2 },
        data: { memory },
      }
    })
  }, [graph.nodes])

  const edges = useMemo<WeightedFlowEdge[]>(
    () =>
      graph.edges.map((edge) => ({
        id: edge.id,
        type: 'weighted',
        source: edge.source,
        target: edge.target,
        data: { weight: edge.weight, relationType: edge.relation_type },
      })),
    [graph.edges],
  )

  // ReactFlow usa defaultNodes (no controlado): se remonta cuando cambian los datos.
  const flowKey = useMemo(
    () => nodes.map((n) => n.id).join('|') + '#' + edges.map((e) => `${e.id}:${e.data?.weight}`).join('|'),
    [nodes, edges],
  )

  const selectedNode = graph.nodes.find((node) => node.id === selectedId) ?? null
  const profileName = (id: string) => profiles.find((profile) => profile.id === id)?.name ?? id
  const legendProfiles = profiles.filter((p) => graph.nodes.some((n) => n.profile_id === p.id))

  return (
    <section className="flex h-full min-h-[640px] flex-col">
      <PageHeader
        title="Memory Graph"
        description="Recuerdos como nodos y sus relaciones como aristas. Tamaño = importancia; grosor = fuerza de la relación."
        aside={result.isMock ? <MockBadge /> : undefined}
      />

      <div className="mb-4 grid gap-3 rounded-xl border border-border bg-surface p-4 sm:grid-cols-2 xl:grid-cols-5">
        <ProfileSelect
          id="graph-profile"
          label="Perfil"
          profiles={profiles}
          value={profileId}
          onChange={(id) => {
            setProfileId(id)
            setSelectedId(null)
          }}
          emptyLabel="Todos"
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="graph-category" className={labelClass}>Categoría</label>
          <select id="graph-category" value={category} onChange={(e) => setCategory(e.target.value)} className={fieldClass}>
            <option value="">Todas</option>
            {categories.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="graph-status" className={labelClass}>Estado</label>
          <select
            id="graph-status"
            value={status}
            onChange={(e) => setStatus(e.target.value as MemoryStatus | '')}
            className={fieldClass}
          >
            <option value="">Todos</option>
            {statuses.map((s) => (
              <option key={s} value={s}>{STATUS_LABEL[s]}</option>
            ))}
          </select>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="graph-weight" className={labelClass}>
            Peso mínimo de arista: <span className="tabular-nums text-text">{minWeight.toFixed(2)}</span>
          </label>
          <input
            id="graph-weight"
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={minWeight}
            onChange={(e) => setMinWeight(Number(e.target.value))}
            className="mt-2 accent-[var(--color-accent)]"
          />
        </div>
        <label className="flex cursor-pointer items-center gap-2.5 self-end pb-2 text-sm">
          <input
            type="checkbox"
            checked={includeInactive}
            onChange={(e) => setIncludeInactive(e.target.checked)}
            className="size-4 accent-[var(--color-accent)]"
          />
          Incluir pendientes, archivados y expirados
        </label>
      </div>

      {result.isMock && (
        <p className="mb-3 text-sm text-muted">
          El backend no responde: se muestra el grafo de ejemplo (sus relaciones y pesos son de demo).{' '}
          <button type="button" onClick={result.refetch} className="cursor-pointer text-accent underline">
            Reintentar
          </button>
        </p>
      )}

      <div className="mb-3 empty:hidden">
        <ApiErrorNotice error={result.error} action="cargar el grafo" onRetry={result.refetch} />
      </div>

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-h-0 flex-col gap-3">
          <div className="relative min-h-[360px] flex-1 overflow-hidden rounded-xl border border-border bg-surface">
            {graph.nodes.length === 0 && !result.isLoading ? (
              <p className="absolute inset-0 flex items-center justify-center text-sm text-muted">
                {result.error ? 'Sin datos del grafo.' : 'No hay recuerdos con estos filtros.'}
              </p>
            ) : (
              <ReactFlow
                key={flowKey}
                defaultNodes={nodes}
                defaultEdges={edges}
                nodeTypes={nodeTypes}
                edgeTypes={edgeTypes}
                colorMode="dark"
                fitView
                fitViewOptions={{ padding: 0.2 }}
                nodesConnectable={false}
                onNodeClick={(_, node) => setSelectedId(node.id)}
                onPaneClick={() => setSelectedId(null)}
                aria-label="Grafo de recuerdos"
              >
                <Background gap={28} color="#1c2444" />
                <Controls showInteractive={false} />
              </ReactFlow>
            )}
          </div>
          <p className="text-xs text-muted">
            {graph.nodes.length} nodos · {graph.edges.length} aristas
            {result.isFetching && !result.isLoading && ' · actualizando…'}
          </p>
          <Legend profiles={legendProfiles} />
        </div>

        <NodeDetailPanel
          node={selectedNode}
          memory={memories.memories.find((memory) => memory.id === selectedId)}
          nodes={graph.nodes}
          edges={graph.edges}
          profileName={profileName}
        />
      </div>
    </section>
  )
}
