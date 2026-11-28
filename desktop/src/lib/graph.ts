// Única fuente de la codificación visual del grafo: la usan los nodos, las
// aristas y la leyenda, para que la leyenda nunca mienta.

const NODE_MIN_PX = 52
const NODE_MAX_PX = 128
const EDGE_MIN_PX = 1.5
const EDGE_MAX_PX = 9

const clamp01 = (value: number) => Math.min(1, Math.max(0, value))

/** Diámetro del nodo en px para una importancia en [0, 1]. */
export function nodeDiameter(importance: number) {
  return NODE_MIN_PX + clamp01(importance) * (NODE_MAX_PX - NODE_MIN_PX)
}

/** Grosor de la arista en px para un peso en [0, 1]. */
export function edgeThickness(weight: number) {
  return EDGE_MIN_PX + clamp01(weight) * (EDGE_MAX_PX - EDGE_MIN_PX)
}

/** Disposición circular simple: centros de `count` puntos sobre un círculo. */
export function circularLayout(count: number, radius = 210) {
  return Array.from({ length: count }, (_, index) => {
    const angle = (2 * Math.PI * index) / Math.max(count, 1) - Math.PI / 2
    return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius }
  })
}

const NODE_GAP_PX = 36

/**
 * Agrupa los nodos por perfil (la dimensión que MEMORA aísla): cada perfil es
 * un círculo de nodos y los grupos se reparten en un círculo mayor. Es
 * determinista, así que el mismo grafo siempre se dibuja igual. Devuelve el
 * centro de cada nodo por id.
 */
export function clusteredLayout(nodes: { id: string; profile_id: string; importance: number }[]) {
  const groups = new Map<string, typeof nodes>()
  for (const node of nodes) {
    const group = groups.get(node.profile_id) ?? []
    group.push(node)
    groups.set(node.profile_id, group)
  }

  // Radio interior de cada grupo: lo justo para que sus nodos no se solapen.
  const clusters = [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    // Orden estable dentro del grupo: el backend puede devolver los nodos en otro orden.
    .map(([profileId, unsorted]) => [profileId, [...unsorted].sort((a, b) => a.id.localeCompare(b.id))] as const)
    .map(([profileId, members]) => {
      const largest = Math.max(...members.map((m) => nodeDiameter(m.importance)))
      const inner =
        members.length === 1
          ? 0
          : Math.max(largest * 0.6, (members.length * (largest + NODE_GAP_PX)) / (2 * Math.PI))
      return { profileId, members, inner, extent: inner + largest / 2 }
    })

  // Grupos vecinos en el anillo: la cuerda 2R·sin(π/k) debe superar dos extensiones + hueco.
  const maxExtent = Math.max(0, ...clusters.map((c) => c.extent))
  const ringRadius =
    clusters.length <= 1
      ? 0
      : (2 * maxExtent + NODE_GAP_PX) / (2 * Math.sin(Math.PI / clusters.length))

  const positions = new Map<string, { x: number; y: number }>()
  const centers = circularLayout(clusters.length, ringRadius)
  clusters.forEach((cluster, index) => {
    const local = circularLayout(cluster.members.length, cluster.inner)
    cluster.members.forEach((member, memberIndex) => {
      positions.set(member.id, {
        x: centers[index].x + local[memberIndex].x,
        y: centers[index].y + local[memberIndex].y,
      })
    })
  })
  return positions
}
