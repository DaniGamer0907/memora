import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useCreateProfile, useUpdateProfile } from '../../api/hooks.ts'
import type { AgentProfile, ProfilePolicy } from '../../api/models.ts'
import { fieldClass, labelClass, primaryButton, secondaryButton } from '../../lib/ui.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'

export type EditorState =
  | { mode: 'create' }
  | { mode: 'edit'; profile: AgentProfile }
  | { mode: 'duplicate'; profile: AgentProfile }

type ProfileEditorProps = {
  state: EditorState | null
  onClose: () => void
}

type FormValues = {
  name: string
  description: string
  allow: string
  deny: string
  consent: string
  retention: string
  maxRetrieval: string
  allowShared: boolean
  requireConfirmation: boolean
  syntheticOnly: boolean
}

// Mismo patrón que Category en backend/src/memora/domain/models.py.
const CATEGORY_PATTERN = /^[a-z][a-z0-9_]{0,39}$/
const MAX_RETENTION_DAYS = 3650

const listToText = (items: string[] | undefined) => (items ?? []).join(', ')
const textToList = (text: string) =>
  [...new Set(text.split(/[,\n]/).map((item) => item.trim()).filter(Boolean))]

// Una línea por categoría: «categoria: días» o «categoria: sin» (sin expiración).
function retentionToText(retention: ProfilePolicy['retention_days']) {
  return Object.entries(retention ?? {})
    .map(([category, days]) => `${category}: ${days ?? 'sin'}`)
    .join('\n')
}

function textToRetention(text: string): { value: Record<string, number | null>; error: string | null } {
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
    if (!Number.isInteger(parsed) || parsed < 1)
      return { value, error: `Línea ${index + 1}: los días deben ser un entero positivo o «sin».` }
    value[category.trim()] = parsed
  }
  return { value, error: null }
}

function initialValues(state: EditorState): FormValues {
  if (state.mode === 'create') {
    // Valores por defecto de ProfilePolicy en el backend (default deny).
    return {
      name: '',
      description: '',
      allow: '',
      deny: '',
      consent: '',
      retention: '',
      maxRetrieval: '5',
      allowShared: false,
      requireConfirmation: true,
      syntheticOnly: false,
    }
  }
  const { profile } = state
  const { policy } = profile
  return {
    name: state.mode === 'duplicate' ? `${profile.name} (copia)` : profile.name,
    description: profile.description ?? '',
    allow: listToText(policy.allow_categories),
    deny: listToText(policy.deny_categories),
    consent: listToText(policy.sensitive_categories_require_consent),
    retention: retentionToText(policy.retention_days),
    maxRetrieval: String(policy.max_retrieval ?? 5),
    allowShared: policy.allow_shared_scope ?? false,
    requireConfirmation: policy.require_confirmation_for_sensitive ?? true,
    syntheticOnly: policy.synthetic_data_only ?? false,
  }
}

const TITLES = { create: 'Nuevo perfil', edit: 'Editar perfil', duplicate: 'Duplicar perfil' }

/** Crear (POST /profiles), editar (PATCH /profiles/{id}) o duplicar un perfil y su política. */
export default function ProfileEditor({ state, onClose }: ProfileEditorProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (state && !dialog.open) dialog.showModal()
    if (!state && dialog.open) dialog.close()
  }, [state])

  return (
    <dialog
      ref={dialogRef}
      onClose={onClose}
      aria-labelledby="profile-editor-title"
      className="m-auto w-full max-w-2xl rounded-xl border border-border bg-surface p-0 text-text backdrop:bg-black/60"
    >
      {state && (
        <EditorForm
          key={state.mode === 'create' ? 'create' : `${state.mode}-${state.profile.id}`}
          state={state}
          onClose={onClose}
        />
      )}
    </dialog>
  )
}

function EditorForm({ state, onClose }: { state: EditorState; onClose: () => void }) {
  const [values, setValues] = useState<FormValues>(() => initialValues(state))
  const [formError, setFormError] = useState<string | null>(null)
  const create = useCreateProfile()
  const update = useUpdateProfile()
  const mutation = state.mode === 'edit' ? update : create

  const set = <K extends keyof FormValues>(key: K, value: FormValues[K]) =>
    setValues((current) => ({ ...current, [key]: value }))

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    setFormError(null)
    const retention = textToRetention(values.retention)
    if (retention.error) return setFormError(retention.error)
    const maxRetrieval = Number(values.maxRetrieval)
    if (!Number.isInteger(maxRetrieval) || maxRetrieval < 1 || maxRetrieval > 50)
      return setFormError('El máximo por consulta debe ser un entero entre 1 y 50.')
    const allow = textToList(values.allow)
    const deny = textToList(values.deny)
    const consent = textToList(values.consent)
    const invalid = [...allow, ...deny, ...consent, ...Object.keys(retention.value)].filter(
      (category) => !CATEGORY_PATTERN.test(category),
    )
    if (invalid.length > 0)
      return setFormError(
        `Categorías no válidas: ${[...new Set(invalid)].join(', ')}. Usa minúsculas, números y «_», empezando por letra (máx. 40).`,
      )
    const overlap = allow.filter((category) => deny.includes(category))
    if (overlap.length > 0)
      return setFormError(`Una categoría no puede estar permitida y denegada a la vez: ${overlap.join(', ')}.`)

    const policy: ProfilePolicy = {
      allow_categories: allow,
      deny_categories: deny,
      sensitive_categories_require_consent: consent,
      sensitive_categories_require_consent: textToList(values.consent),
      retention_days: retention.value,
      max_retrieval: maxRetrieval,
      allow_shared_scope: values.allowShared,
      require_confirmation_for_sensitive: values.requireConfirmation,
      synthetic_data_only: values.syntheticOnly,
    }
    const body = { name: values.name.trim(), description: values.description.trim() || null, policy }

    if (state.mode === 'edit') {
      update.mutate({ id: state.profile.id, body }, { onSuccess: onClose })
    } else {
      create.mutate(body, { onSuccess: onClose })
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex max-h-[85vh] flex-col">
      <div className="border-b border-border px-6 py-4">
        <h2 id="profile-editor-title" className="text-lg font-semibold">{TITLES[state.mode]}</h2>
        <p className="mt-0.5 text-sm text-muted">
          La política se aplica en el backend. Lo que no esté permitido no se guarda ni se recupera.
          {state.mode === 'edit' && <> · <span className="font-mono">{state.profile.id}</span></>}
        </p>
      </div>

      <div className="flex flex-col gap-4 overflow-y-auto px-6 py-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="pe-name" className={labelClass}>Nombre</label>
            <input id="pe-name" required maxLength={120} value={values.name} onChange={(e) => set('name', e.target.value)} className={fieldClass} />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="pe-max" className={labelClass}>Máx. recuerdos por consulta (1–50)</label>
            <input id="pe-max" type="number" min={1} max={50} value={values.maxRetrieval} onChange={(e) => set('maxRetrieval', e.target.value)} className={`${fieldClass} w-28`} />
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="pe-desc" className={labelClass}>Descripción</label>
          <textarea id="pe-desc" rows={2} maxLength={500} value={values.description} onChange={(e) => set('description', e.target.value)} className={`${fieldClass} resize-y`} />
          <textarea id="pe-desc" rows={2} value={values.description} onChange={(e) => set('description', e.target.value)} className={`${fieldClass} resize-y`} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="pe-allow" className={labelClass}>Categorías permitidas (separadas por comas)</label>
          <textarea id="pe-allow" rows={2} value={values.allow} onChange={(e) => set('allow', e.target.value)} placeholder="destination, travel_budget" className={`${fieldClass} resize-y font-mono`} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="pe-deny" className={labelClass}>Categorías denegadas</label>
          <textarea id="pe-deny" rows={2} value={values.deny} onChange={(e) => set('deny', e.target.value)} className={`${fieldClass} resize-y font-mono`} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="pe-consent" className={labelClass}>Categorías sensibles que requieren consentimiento</label>
          <textarea id="pe-consent" rows={2} value={values.consent} onChange={(e) => set('consent', e.target.value)} placeholder="health, allergy" className={`${fieldClass} resize-y font-mono`} />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="pe-retention" className={labelClass}>
            Retención por categoría: una por línea, «categoria: días» o «categoria: sin» (sin expiración)
          </label>
          <textarea id="pe-retention" rows={3} value={values.retention} onChange={(e) => set('retention', e.target.value)} placeholder={'travel_budget: 90\ntravel_preferences: sin'} className={`${fieldClass} resize-y font-mono`} />
        </div>
        <div className="flex flex-col gap-2 text-sm">
          <label className="flex cursor-pointer items-center gap-2.5">
            <input type="checkbox" checked={values.requireConfirmation} onChange={(e) => set('requireConfirmation', e.target.checked)} className="size-4 accent-[var(--color-accent)]" />
            Pedir confirmación antes de guardar datos sensibles
          </label>
          <label className="flex cursor-pointer items-center gap-2.5">
            <input type="checkbox" checked={values.allowShared} onChange={(e) => set('allowShared', e.target.checked)} className="size-4 accent-[var(--color-accent)]" />
            Puede leer recuerdos marcados como compartidos
          </label>
          <label className="flex cursor-pointer items-center gap-2.5">
            <input type="checkbox" checked={values.syntheticOnly} onChange={(e) => set('syntheticOnly', e.target.checked)} className="size-4 accent-[var(--color-accent)]" />
            Solo datos sintéticos (perfil de demo)
          </label>
        </div>

        {formError && (
          <p role="alert" className="rounded-lg border border-danger/40 bg-danger/10 px-4 py-2.5 text-sm">{formError}</p>
        )}
        <ApiErrorNotice
          error={mutation.error}
          action={state.mode === 'edit' ? 'guardar el perfil' : 'crear el perfil'}
        />
      </div>

      <div className="flex justify-end gap-2 border-t border-border px-6 py-4">
        <button type="button" onClick={onClose} className={secondaryButton}>Cancelar</button>
        <button type="submit" disabled={mutation.isPending || values.name.trim() === ''} className={primaryButton}>
          {mutation.isPending ? 'Guardando…' : state.mode === 'edit' ? 'Guardar cambios' : 'Crear perfil'}
        </button>
      </div>
    </form>
  )
}
