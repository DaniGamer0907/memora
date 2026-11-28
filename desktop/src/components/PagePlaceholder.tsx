import PageHeader from './PageHeader.tsx'

type PagePlaceholderProps = {
  title: string
  description: string
  sprint: string
}

// Pantallas que aún no existen: título, qué contendrán y en qué sprint llegan.
export default function PagePlaceholder({ title, description, sprint }: PagePlaceholderProps) {
  return (
    <section>
      <PageHeader title={title} description={description} />
      <div className="rounded-xl border border-dashed border-border bg-surface px-6 py-10 text-center text-sm text-muted">
        Pantalla pendiente · se construye en el {sprint}.
      </div>
    </section>
  )
}
