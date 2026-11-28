import { describe, expect, it } from 'vitest'
import { buildSuggestions, normalize } from './search.ts'

const NAV = [
  { path: '/overview', label: 'Overview' },
  { path: '/graph', label: 'Memory Graph' },
  { path: '/memories', label: 'Memory Explorer' },
]
const PROFILES = [
  { id: 'travel_agent', name: 'Travel Agent' },
  { id: 'tutor_agent', name: 'Tutor Agent' },
]

describe('normalize', () => {
  it('quita tildes, mayúsculas y espacios', () => {
    expect(normalize('  Categoría ÚNICA ')).toBe('categoria unica')
  })
})

describe('buildSuggestions', () => {
  it('sin texto no sugiere nada', () => {
    expect(buildSuggestions('   ', NAV, PROFILES)).toEqual([])
  })

  it('la primera sugerencia siempre busca en los recuerdos, con el texto codificado', () => {
    const [first] = buildSuggestions('viaje & hotel', NAV, PROFILES)
    expect(first.kind).toBe('memories')
    expect(first.to).toBe('/memories?q=viaje%20%26%20hotel')
  })

  it('sugiere pantallas por nombre sin distinguir tildes ni mayúsculas', () => {
    const screens = buildSuggestions('MEMÓRY', NAV, PROFILES).filter((s) => s.kind === 'screen')
    expect(screens.map((s) => s.to)).toEqual(['/graph', '/memories'])
  })

  it('sugiere perfiles por nombre o id y lleva a sus recuerdos', () => {
    const byName = buildSuggestions('tutor', NAV, PROFILES).filter((s) => s.kind === 'profile')
    expect(byName.map((s) => s.to)).toEqual(['/memories?profile=tutor_agent'])
    const byId = buildSuggestions('_agent', NAV, PROFILES).filter((s) => s.kind === 'profile')
    expect(byId).toHaveLength(2)
  })
})
