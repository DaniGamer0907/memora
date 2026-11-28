import { profileColor } from '../../lib/colors.ts'
import { edgeThickness, nodeDiameter } from '../../lib/graph.ts'

// Las muestras usan las mismas funciones que nodos y aristas, a escala reducida
// para los círculos (el grosor de línea va a tamaño real).
const NODE_SAMPLE_SCALE = 0.3
const LEVELS = [
  { label: 'Baja', value: 0.2 },
  { label: 'Media', value: 0.6 },
  { label: 'Alta', value: 1 },
]

type LegendProps = {
  profiles: { id: string; name: string }[]
}

export default function Legend({ profiles }: LegendProps) {
  return (
    <div className="flex flex-wrap gap-x-8 gap-y-3 rounded-xl border border-border bg-surface/90 px-4 py-3 text-xs text-muted backdrop-blur">
      <div>
        <p className="mb-2 text-text">Tamaño del nodo = importancia</p>
        <div className="flex items-end gap-4">
          {LEVELS.map((level) => (
            <div key={level.label} className="flex flex-col items-center gap-1">
              <span
                className="rounded-full bg-muted"
                style={{
                  width: nodeDiameter(level.value) * NODE_SAMPLE_SCALE,
                  height: nodeDiameter(level.value) * NODE_SAMPLE_SCALE,
                }}
              />
              {level.label}
            </div>
          ))}
        </div>
      </div>

      <div>
        <p className="mb-2 text-text">Grosor de la arista = fuerza de la relación</p>
        <div className="flex items-end gap-4">
          {LEVELS.map((level) => (
            <div key={level.label} className="flex flex-col items-center gap-1">
              <span className="flex h-3 items-center">
                <span
                  className="block w-12 rounded-full bg-[#7c6cf0]"
                  style={{ height: edgeThickness(level.value) }}
                />
              </span>
              {level.label}
            </div>
          ))}
        </div>
      </div>

      <div>
        <p className="mb-2 text-text">Color = perfil de agente</p>
        <ul className="flex flex-col gap-1">
          {profiles.map((profile) => (
            <li key={profile.id} className="flex items-center gap-2">
              <span
                className="size-2.5 rounded-full"
                style={{ background: profileColor(profile.id) }}
              />
              {profile.name}
            </li>
          ))}
          <li className="flex items-center gap-2">
            <span className="size-2.5 rounded-full border border-dashed border-white/70" />
            Borde discontinuo = no activo
          </li>
        </ul>
      </div>
    </div>
  )
}
