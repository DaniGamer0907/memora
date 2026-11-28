import { useEffect, useRef, useState } from 'react'
import { useApproveMemory } from '../../api/hooks.ts'
import type { Sensitivity } from '../../api/models.ts'
import { isSensitive, SENSITIVITY_LABEL } from '../../lib/memory.ts'
import { primaryButton, secondaryButton } from '../../lib/ui.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'

export type ConsentTarget = {
  memoryId: string
  /** Texto que el usuario ya ve (candidato de su propio mensaje). */
  summary: string
  category: string
  profileName: string
  sensitivity: Sensitivity | undefined
}

type ConsentDialogProps = {
  target: ConsentTarget | null
  onClose: () => void
  onApproved: (memoryId: string) => void
}

/**
 * Aprobación explícita de un recuerdo pendiente (POST /memories/{id}/approve).
 * Para datos sensibles exige marcar el consentimiento: el backend vuelve a
 * validarlo, este diálogo solo recoge la decisión del usuario (docs/05).
 */
export default function ConsentDialog({ target, onClose, onApproved }: ConsentDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [consentChecked, setConsentChecked] = useState(false)
  const approve = useApproveMemory()
  const sensitive = isSensitive(target?.sensitivity)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (target && !dialog.open) dialog.showModal()
    if (!target && dialog.open) dialog.close()
  }, [target])

  const handleClose = () => {
    setConsentChecked(false)
    approve.reset()
    onClose()
  }

  const handleApprove = () => {
    if (!target) return
    approve.mutate(
      { id: target.memoryId, grantConsent: sensitive && consentChecked },
      {
        onSuccess: () => {
          onApproved(target.memoryId)
          handleClose()
        },
      },
    )
  }

  return (
    <dialog
      ref={dialogRef}
      onClose={handleClose}
      aria-labelledby="consent-title"
      className="m-auto w-full max-w-lg rounded-xl border border-border bg-surface p-0 text-text backdrop:bg-black/60"
    >
      {target && (
        <div className="flex flex-col gap-4 p-6">
          <div>
            <h2 id="consent-title" className="text-lg font-semibold">
              {sensitive ? 'Consentimiento para un dato sensible' : 'Aprobar recuerdo'}
            </h2>
            <p className="mt-1 text-sm text-muted">
              Perfil <span className="text-text">{target.profileName}</span> · categoría{' '}
              <span className="font-mono text-text">{target.category}</span>
              {sensitive && target.sensitivity && <> · {SENSITIVITY_LABEL[target.sensitivity]}</>}
            </p>
          </div>

          <p className="rounded-lg border border-border bg-surface-2 px-4 py-3 text-sm">{target.summary}</p>

          {sensitive && (
            <label className="flex cursor-pointer items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={consentChecked}
                onChange={(event) => setConsentChecked(event.target.checked)}
                className="mt-0.5 size-4 accent-[var(--color-accent)]"
              />
              <span>
                Doy mi consentimiento explícito para que este perfil guarde este dato. Solo este
                perfil podrá recuperarlo. Es un dato ficticio de demo, no un uso clínico.
              </span>
            </label>
          )}

          <ApiErrorNotice error={approve.error} action="aprobar el recuerdo" />

          <div className="flex justify-end gap-2">
            <button type="button" onClick={handleClose} className={secondaryButton}>
              Cancelar
            </button>
            <button
              type="button"
              onClick={handleApprove}
              disabled={approve.isPending || (sensitive && !consentChecked)}
              className={primaryButton}
            >
              {approve.isPending ? 'Guardando…' : sensitive ? 'Dar consentimiento y guardar' : 'Aprobar y guardar'}
            </button>
          </div>
        </div>
      )}
    </dialog>
  )
}
