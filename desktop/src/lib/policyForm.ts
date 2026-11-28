// Conversión entre los campos de texto del editor de perfiles y ProfilePolicy.
// Funciones puras, testeadas en policyForm.test.ts.
import type { ProfilePolicy } from '../api/models.ts'

// Mismo patrón que Category en backend/src/memora/domain/models.py.
export const CATEGORY_PATTERN = /^[a-z][a-z0-9_]{0,39}$/
export const MAX_RETENTION_DAYS = 3650

export const listToText = (items: string[] | undefined) => (items ?? []).join(', ')
export const textToList = (text: string) =>
  [...new Set(text.split(/[,\n]/).map((item) => item.trim()).filter(Boolean))]

// Una línea por categoría: «categoria: días» o «categoria: sin» (sin expiración).
export function retentionToText(retention: ProfilePolicy['retention_days']) {
  return Object.entries(retention ?? {})
    .map(([category, days]) => `${category}: ${days ?? 'sin'}`)
    .join('\n')
}

export function textToRetention(text: string): { value: Record<string, number | null>; error: string | null } {
  const value: Record<string, number | null> = {}
  for (const [index, rawLine] of text.split('\n').entries()) {
    const line = rawLine.trim()
    if (!line) continue
    const match = /^([^:]+):\s*(\S+)$/.exec(line)
    if (!match) return { value, error: `Línea ${index + 1}: usa «categoria: días» o «categoria: sin».` }
    const [, category, days] = match
    if (days.toLowerCase() === 'sin') {
      value[category.trim()] = null
      continue
    }
    const parsed = Number(days)
    if (!Number.isInteger(parsed) || parsed < 1 || parsed > MAX_RETENTION_DAYS)
      return {
        value,
        error: `Línea ${index + 1}: los días deben ser un entero entre 1 y ${MAX_RETENTION_DAYS}, o «sin».`,
      }
    value[category.trim()] = parsed
  }
  return { value, error: null }
}
