import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import type { GraphNode } from '../../api/models.ts'
import { profileColor } from '../../lib/colors.ts'
import { nodeDiameter } from '../../lib/graph.ts'

export type MemoryFlowNode = Node<{ memory: GraphNode }, 'memory'>

// Las aristas van de centro a centro y el círculo opaco tapa el tramo interior,
// así que los handles se colocan en el centro y no se muestran.
const CENTER_HANDLE = {
  top: '50%',
  left: '50%',
  transform: 'translate(-50%, -50%)',
  width: 1,
  height: 1,
  minWidth: 0,
  minHeight: 0,
  opacity: 0,
  pointerEvents: 'none',
} as const

export default function MemoryNode({ data, selected }: NodeProps<MemoryFlowNode>) {
  const { memory } = data
  const size = nodeDiameter(memory.importance)
  const color = profileColor(memory.profile_id)
  const inactive = memory.status !== 'active'

  return (
    <div
      title={`${memory.label} · importancia ${memory.importance.toFixed(2)}`}
      className="flex items-center justify-center rounded-full text-center font-medium text-white"
      style={{
        width: size,
        height: size,
        fontSize: Math.max(10, size / 8.5),
        background: `radial-gradient(circle at 35% 30%, color-mix(in oklab, ${color} 80%, white), color-mix(in oklab, ${color} 55%, #070b1a))`,
        border: inactive ? '2px dashed rgb(255 255 255 / 0.7)' : '2px solid rgb(255 255 255 / 0.18)',
        boxShadow: selected ? `0 0 0 3px #070b1a, 0 0 0 6px ${color}` : `0 0 22px ${color}55`,
      }}
    >
      <Handle type="target" position={Position.Top} style={CENTER_HANDLE} isConnectable={false} />
      {/* El backend usa el contenido completo como label: se recorta a 3 líneas
          dentro del círculo; el texto entero queda en el title y en el panel. */}
      <span className="line-clamp-3 px-3 leading-tight break-words">{memory.label}</span>
      <Handle type="source" position={Position.Top} style={CENTER_HANDLE} isConnectable={false} />
    </div>
  )
}
