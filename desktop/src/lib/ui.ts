// Clases compartidas de formularios y botones (tema oscuro de index.css).

export const fieldClass =
  'rounded-lg border border-border bg-surface-2 px-3 py-2 text-sm text-text placeholder:text-muted disabled:opacity-60'

export const labelClass = 'text-xs text-muted'

const buttonBase =
  'inline-flex cursor-pointer items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50'

export const primaryButton = `${buttonBase} bg-accent text-white hover:bg-accent/85`
export const secondaryButton = `${buttonBase} border border-border bg-surface-2 text-text hover:bg-border`
export const dangerButton = `${buttonBase} border border-danger/50 bg-danger/10 text-danger hover:bg-danger/20`

export const chipClass = 'rounded-md border px-2 py-0.5 text-xs'
