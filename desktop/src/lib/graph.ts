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

/** Disposición circular simple; basta para el grafo mínimo del Sprint 0. */
export function circularLayout(count: number, radius = 210) {
  return Array.from({ length: count }, (_, index) => {
    const angle = (2 * Math.PI * index) / Math.max(count, 1) - Math.PI / 2
    return { x: Math.cos(angle) * radius, y: Math.sin(angle) * radius }
  })
}
