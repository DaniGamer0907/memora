import { describe, expect, it } from 'vitest'
import { clusteredLayout, edgeThickness, nodeDiameter } from './graph.ts'

type TestNode = { id: string; profile_id: string; importance: number }

function nodes(profile: string, count: number, importance = 0.5): TestNode[] {
  return Array.from({ length: count }, (_, i) => ({ id: `${profile}-${i}`, profile_id: profile, importance }))
}

describe('nodeDiameter / edgeThickness', () => {
  it('crecen con el valor y se limitan a [0, 1]', () => {
    expect(nodeDiameter(1)).toBeGreaterThan(nodeDiameter(0))
    expect(nodeDiameter(5)).toBe(nodeDiameter(1))
    expect(nodeDiameter(-1)).toBe(nodeDiameter(0))
    expect(edgeThickness(1)).toBeGreaterThan(edgeThickness(0))
  })
})

describe('clusteredLayout', () => {
  const graph = [...nodes('travel', 6, 0.9), ...nodes('tutor', 3, 0.4), ...nodes('health', 1, 1)]

  it('da posición a todos los nodos y es determinista', () => {
    const a = clusteredLayout(graph)
    const b = clusteredLayout([...graph].reverse())
    expect(a.size).toBe(graph.length)
    for (const node of graph) expect(b.get(node.id)).toEqual(a.get(node.id))
  })

  it('ningún par de nodos se solapa', () => {
    const positions = clusteredLayout(graph)
    for (let i = 0; i < graph.length; i++) {
      for (let j = i + 1; j < graph.length; j++) {
        const p = positions.get(graph[i].id)!
        const q = positions.get(graph[j].id)!
        const minDistance = (nodeDiameter(graph[i].importance) + nodeDiameter(graph[j].importance)) / 2
        expect(Math.hypot(p.x - q.x, p.y - q.y)).toBeGreaterThanOrEqual(minDistance)
      }
    }
  })

  it('un solo perfil con un solo nodo queda en el centro', () => {
    const center = clusteredLayout(nodes('solo', 1)).get('solo-0')!
    expect(center.x).toBeCloseTo(0)
    expect(center.y).toBeCloseTo(0)
  })
})
