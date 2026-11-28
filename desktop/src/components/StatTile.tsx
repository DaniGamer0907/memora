import type { ReactNode } from 'react'

type StatTileProps = {
  label: string
  /** null = el dato no está disponible; nunca se rellena con un número inventado. */
  value: ReactNode | null
  hint?: ReactNode
  tone?: 'default' | 'ok' | 'warn' | 'danger'
}

const TONE = {
  default: 'text-text',
  ok: 'text-ok',
  warn: 'text-warn',
  danger: 'text-danger',
}

export default function StatTile({ label, value, hint, tone = 'default' }: StatTileProps) {
  return (
    <div className="rounded-xl border border-border bg-surface px-4 py-3.5">
      <p className="text-xs text-muted">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${value === null ? 'text-muted' : TONE[tone]}`}>
        {value === null ? 'n/d' : value}
      </p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  )
}
