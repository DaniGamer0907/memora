// Etiquetas y formato de recuerdos para la UI. Solo presentación: las
// decisiones (política, consentimiento, estado) las toma siempre el backend.
import type { MemoryKind, MemoryScope, MemoryStatus, PolicyDecision, Sensitivity } from '../api/models.ts'

export const STATUS_OPTIONS: MemoryStatus[] = [
  'active',
  'pending',
  'archived',
  'expired',
  'superseded',
  'deleted',
]
export const KIND_OPTIONS: MemoryKind[] = ['semantic', 'episodic', 'procedural']
export const SCOPE_OPTIONS: MemoryScope[] = ['profile', 'shared']

export const STATUS_LABEL: Record<MemoryStatus, string> = {
  active: 'Activo',
  pending: 'Pendiente',
  archived: 'Archivado',
  expired: 'Expirado',
  superseded: 'Reemplazado',
  deleted: 'Eliminado',
}

export const STATUS_TONE: Record<MemoryStatus, string> = {
  active: 'border-ok/40 text-ok',
  pending: 'border-warn/40 text-warn',
  archived: 'border-border text-muted',
  expired: 'border-border text-muted',
  superseded: 'border-border text-muted',
  deleted: 'border-danger/40 text-danger',
}

export const KIND_LABEL: Record<MemoryKind, string> = {
  semantic: 'Semántica',
  episodic: 'Episódica',
  procedural: 'Procedimental',
}

export const SCOPE_LABEL: Record<MemoryScope, string> = {
  profile: 'Perfil',
  shared: 'Compartido',
}

export const SENSITIVITY_LABEL: Record<Sensitivity, string> = {
  normal: 'Normal',
  sensitive: 'Sensible',
  health_sensitive: 'Salud (sensible)',
}

export const DECISION_LABEL: Record<PolicyDecision, string> = {
  allow: 'Permitido',
  deny: 'Denegado',
  require_consent: 'Requiere consentimiento',
  require_approval: 'Requiere aprobación',
}

export const DECISION_TONE: Record<PolicyDecision, string> = {
  allow: 'border-ok/40 bg-ok/10 text-ok',
  deny: 'border-danger/40 bg-danger/10 text-danger',
  require_consent: 'border-warn/40 bg-warn/10 text-warn',
  require_approval: 'border-accent/40 bg-accent/10 text-accent',
}

export const isSensitive = (sensitivity: Sensitivity | undefined) =>
  sensitivity !== undefined && sensitivity !== 'normal'

/** Fechas UTC del backend mostradas en hora local (docs/04). */
export function formatDate(iso: string | null | undefined) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' })
}

/** `value` es JSON libre: se muestra tal cual si es texto, o serializado. */
export function formatValue(value: unknown) {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'string') return value
  return JSON.stringify(value)
}

export const formatScore = (score: number | null | undefined) =>
  score === null || score === undefined ? '—' : score.toFixed(2)
