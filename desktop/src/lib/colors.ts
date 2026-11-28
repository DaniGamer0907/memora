// Color por perfil: es la dimensión que MEMORA aísla, así que es la que se ve en el grafo.
const PROFILE_COLORS: Record<string, string> = {
  travel_agent: '#8b5cf6',
  shopping_agent: '#f59e0b',
  tutor_agent: '#34d399',
  health_context_demo: '#f472b6',
}

// Perfiles creados por el usuario: color estable derivado del id.
const FALLBACK_COLORS = ['#38bdf8', '#a3e635', '#fb7185', '#22d3ee', '#c084fc']

export function profileColor(profileId: string) {
  const known = PROFILE_COLORS[profileId]
  if (known) return known
  let hash = 0
  for (const char of profileId) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return FALLBACK_COLORS[hash % FALLBACK_COLORS.length]
}
