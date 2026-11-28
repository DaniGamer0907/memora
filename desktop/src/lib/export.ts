import { api } from '../api/client.ts'
import type { Memory } from '../api/models.ts'

const PAGE_SIZE = 200 // máximo que acepta GET /memories

/** Recorre GET /memories por páginas y devuelve todos los recuerdos que el backend expone. */
async function fetchAllMemories(): Promise<Memory[]> {
  const all: Memory[] = []
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await api.listMemories({ limit: PAGE_SIZE, offset })
    all.push(...page.items)
    if (page.items.length < PAGE_SIZE || all.length >= page.total) return all
  }
}

/** Descarga un JSON con los recuerdos tal como los devuelve el backend. */
export async function exportMemoriesJson() {
  const memories = await fetchAllMemories()
  const exportedAt = new Date().toISOString()
  const payload = { exported_at: exportedAt, source: 'GET /memories', count: memories.length, memories }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `memora-export-${exportedAt.slice(0, 19).replace(/[:T]/g, '-')}.json`
  link.click()
  URL.revokeObjectURL(url)
  return memories.length
}
