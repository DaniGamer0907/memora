import { ApiError } from '../api/client.ts'

type ApiErrorNoticeProps = {
  error: unknown
  /** Qué se intentaba hacer, p. ej. «ingestar el mensaje». */
  action: string
  onRetry?: () => void
}

/**
 * Explica un fallo de la API sin inventar datos. Distingue backend apagado,
 * endpoint aún sin implementar (501) y error real del backend.
 */
export default function ApiErrorNotice({ error, action, onRetry }: ApiErrorNoticeProps) {
  if (!error) return null

  let title = `No se pudo ${action}.`
  let detail = error instanceof Error ? error.message : String(error)
  let tone = 'border-danger/40 bg-danger/10'

  if (error instanceof ApiError && error.isNetworkError) {
    title = `Para ${action} hace falta el backend.`
    detail = `${error.message}. Esta acción la ejecuta el motor de memoria; el frontend no la simula.`
    tone = 'border-warn/40 bg-warn/10'
  } else if (error instanceof ApiError && error.isNotImplemented) {
    title = `El backend todavía no implementa esta acción.`
    detail = error.message
    tone = 'border-warn/40 bg-warn/10'
  }

  return (
    <div role="alert" className={`rounded-lg border px-4 py-3 text-sm ${tone}`}>
      <p className="font-medium">{title}</p>
      <p className="mt-0.5 text-muted">{detail}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 cursor-pointer text-accent underline">
          Reintentar
        </button>
      )}
    </div>
  )
}
