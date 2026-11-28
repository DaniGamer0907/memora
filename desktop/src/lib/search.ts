// Sugerencias de la búsqueda global (D-008): buscar en recuerdos y navegar a
// pantallas o a los recuerdos de un perfil. Función pura para poder testearla.

export type SearchSuggestion = {
  id: string
  kind: 'memories' | 'screen' | 'profile'
  label: string
  hint: string
  to: string
}

type NavLike = { path: string; label: string }
type ProfileLike = { id: string; name: string }

const MAX_PER_GROUP = 5

/** Minúsculas y sin tildes, para que «memoria» encuentre «Memória» y viceversa. */
export function normalize(text: string) {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase().trim()
}

export function buildSuggestions(
  query: string,
  navItems: NavLike[],
  profiles: ProfileLike[],
): SearchSuggestion[] {
  const trimmed = query.trim()
  if (!trimmed) return []
  const needle = normalize(trimmed)

  const memories: SearchSuggestion = {
    id: 'search-memories',
    kind: 'memories',
    label: `Buscar «${trimmed}» en los recuerdos`,
    hint: 'Memory Explorer',
    to: `/memories?q=${encodeURIComponent(trimmed)}`,
  }

  const screens = navItems
    .filter((item) => normalize(item.label).includes(needle))
    .slice(0, MAX_PER_GROUP)
    .map<SearchSuggestion>((item) => ({
      id: `screen-${item.path}`,
      kind: 'screen',
      label: item.label,
      hint: 'Ir a la pantalla',
      to: item.path,
    }))

  const profileMatches = profiles
    .filter((profile) => normalize(profile.name).includes(needle) || normalize(profile.id).includes(needle))
    .slice(0, MAX_PER_GROUP)
    .map<SearchSuggestion>((profile) => ({
      id: `profile-${profile.id}`,
      kind: 'profile',
      label: `Recuerdos de ${profile.name}`,
      hint: 'Memory Explorer filtrado por perfil',
      to: `/memories?profile=${encodeURIComponent(profile.id)}`,
    }))

  // Buscar en recuerdos va primero: es lo que hace Enter sin elegir otra opción.
  return [memories, ...screens, ...profileMatches]
}
