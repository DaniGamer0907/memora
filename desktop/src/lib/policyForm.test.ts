import { describe, expect, it } from 'vitest'
import { CATEGORY_PATTERN, retentionToText, textToList, textToRetention } from './policyForm.ts'

describe('textToList', () => {
  it('separa por comas y saltos de línea, recorta y quita duplicados y vacíos', () => {
    expect(textToList(' a, b\nc ,, a ')).toEqual(['a', 'b', 'c'])
  })
})

describe('textToRetention', () => {
  it('convierte días y «sin» (sin expiración)', () => {
    expect(textToRetention('destination: 30\ntravel_notes: sin\n\n')).toEqual({
      value: { destination: 30, travel_notes: null },
      error: null,
    })
  })

  it('rechaza días fuera de 1–3650 como el backend', () => {
    expect(textToRetention('a: 0').error).toMatch(/Línea 1/)
    expect(textToRetention('a: 3651').error).toMatch(/entre 1 y 3650/)
    expect(textToRetention('a: 2.5').error).not.toBeNull()
  })

  it('rechaza líneas sin el formato «categoria: días»', () => {
    expect(textToRetention('ok: 5\nmal formato').error).toMatch(/Línea 2/)
  })

  it('es la inversa de retentionToText', () => {
    const retention = { destination: 180, travel_preferences: null }
    expect(textToRetention(retentionToText(retention)).value).toEqual(retention)
  })
})

describe('CATEGORY_PATTERN', () => {
  it('acepta lo mismo que Category en domain/models.py', () => {
    expect(CATEGORY_PATTERN.test('travel_budget')).toBe(true)
    expect(CATEGORY_PATTERN.test('a'.repeat(40))).toBe(true)
  })

  it('rechaza mayúsculas, espacios, inicio no alfabético y más de 40 caracteres', () => {
    for (const bad of ['Travel', 'mal categoria', '1abc', '_abc', 'a'.repeat(41)]) {
      expect(CATEGORY_PATTERN.test(bad)).toBe(false)
    }
  })
})
