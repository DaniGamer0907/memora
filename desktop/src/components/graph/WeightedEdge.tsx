import { BaseEdge, getStraightPath, type Edge, type EdgeProps } from '@xyflow/react'
import { edgeThickness } from '../../lib/graph.ts'

export type WeightedFlowEdge = Edge<{ weight: number; relationType: string }, 'weighted'>

export default function WeightedEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  data,
  selected,
}: EdgeProps<WeightedFlowEdge>) {
  const [path] = getStraightPath({ sourceX, sourceY, targetX, targetY })
  const weight = data?.weight ?? 0

  return (
    <BaseEdge
      id={id}
      path={path}
      style={{
        stroke: selected ? '#c4b5fd' : '#7c6cf0',
        strokeWidth: edgeThickness(weight),
        strokeLinecap: 'round',
        opacity: 0.45 + weight * 0.5,
      }}
    />
  )
}
