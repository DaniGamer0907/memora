import { Background, Controls, ReactFlow, type EdgeTypes, type NodeTypes } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useMemo, useState } from 'react'
import { mockGraph, mockMemories, mockProfiles } from '../api/mocks.ts'
import Legend from '../components/graph/Legend.tsx'
import MemoryNode, { type MemoryFlowNode } from '../components/graph/MemoryNode.tsx'
import NodeDetailPanel from '../components/graph/NodeDetailPanel.tsx'
import WeightedEdge, { type WeightedFlowEdge } from '../components/graph/WeightedEdge.tsx'
import MockBadge from '../components/MockBadge.tsx'
import PageHeader from '../components/PageHeader.tsx'
import { circularLayout, nodeDiameter } from '../lib/graph.ts'

const nodeTypes: NodeTypes = { memory: MemoryNode }
const edgeTypes: EdgeTypes = { weighted: WeightedEdge }

// Sprint 0: el grafo sale siempre de los mocks. En el Sprint 3/4 se sustituye
// por GET /graph filtrado por perfil y este mock queda solo como fallback.
const graph = mockGraph
const profiles = mockProfiles

const profileName = (profileId: string) =>
  profiles.find((profile) => profile.id === profileId)?.name ?? profileId

export default function MemoryGraph() {
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const nodes = useMemo<MemoryFlowNode[]>(() => {
    const positions = circularLayout(graph.nodes.length)
    return graph.nodes.map((memory, index) => {
      const size = nodeDiameter(memory.importance)
      return {
        id: memory.id,
        type: 'memory',
        // circularLayout da centros; React Flow posiciona por la esquina superior izquierda.
        position: { x: positions[index].x - size / 2, y: positions[index].y - size / 2 },
        data: { memory },
      }
    })
  }, [])

  const edges = useMemo<WeightedFlowEdge[]>(
    () =>
      graph.edges.map((edge) => ({
        id: edge.id,
        type: 'weighted',
        source: edge.source,
        target: edge.target,
        data: { weight: edge.weight, relationType: edge.relation_type },
      })),
    [],
  )

  const selectedNode = graph.nodes.find((node) => node.id === selectedId) ?? null

  return (
    <section className="flex h-full min-h-[640px] flex-col">
      <PageHeader
        title="Memory Graph"
        description="Recuerdos y relaciones. Grafo mínimo del Sprint 0; el filtro por perfil y los datos reales llegan en el Sprint 4."
        aside={<MockBadge />}
      />

      <div className="grid min-h-0 flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-h-0 flex-col gap-3">
          <div className="min-h-[360px] flex-1 overflow-hidden rounded-xl border border-border bg-surface">
            <ReactFlow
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
          </div>
          <Legend profiles={profiles.filter((p) => graph.nodes.some((n) => n.profile_id === p.id))} />
        </div>

        <NodeDetailPanel
          node={selectedNode}
          memory={mockMemories.find((memory) => memory.id === selectedId)}
          nodes={graph.nodes}
          edges={graph.edges}
          profileName={profileName}
        />
      </div>
    </section>
  )
}
