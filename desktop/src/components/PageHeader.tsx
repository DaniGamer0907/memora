import type { ReactNode } from 'react'

type PageHeaderProps = {
  title: string
  description: string
  /** Etiquetas o acciones a la derecha del título (p. ej. <MockBadge />). */
  aside?: ReactNode
}

export default function PageHeader({ title, description, aside }: PageHeaderProps) {
  return (
    <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold">{title}</h1>
        <p className="mt-1 text-sm text-muted">{description}</p>
      </div>
      {aside}
    </div>
  )
}
