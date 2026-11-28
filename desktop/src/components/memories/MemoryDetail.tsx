import { useState, type FormEvent, type ReactNode } from 'react'
import { useArchiveMemory, useDeleteMemory, useUpdateMemory } from '../../api/hooks.ts'
import type { Memory } from '../../api/models.ts'
import { profileColor } from '../../lib/colors.ts'
import {
  formatDate,
  formatScore,
  formatValue,
  KIND_LABEL,
  SCOPE_LABEL,
  SENSITIVITY_LABEL,
  STATUS_LABEL,
  STATUS_TONE,
} from '../../lib/memory.ts'
import {
  chipClass,
  dangerButton,
  fieldClass,
  labelClass,
  primaryButton,
  secondaryButton,
} from '../../lib/ui.ts'
import ApiErrorNotice from '../ApiErrorNotice.tsx'
import ConsentDialog, { type ConsentTarget } from '../consent/ConsentDialog.tsx'
import MemoryVersions from './MemoryVersions.tsx'

type MemoryDetailProps = {
  memory: Memory | null
  profileName: (profileId: string) => string
  /** Los mocks no se pueden modificar: no hay backend que guarde el cambio. */
  readOnly: boolean
  onDeleted: () => void
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-border py-1.5 last:border-0">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  )
}

type Mode = 'view' | 'edit' | 'archive' | 'delete'

export default function MemoryDetail({ memory, profileName, readOnly, onDeleted }: MemoryDetailProps) {
  if (!memory) {
    return (
      <aside className="rounded-xl border border-border bg-surface p-5 text-sm text-muted">
        Selecciona un recuerdo para ver su detalle, editarlo, archivarlo o ver su historial.
      </aside>
    )
  }
  // key: al cambiar de recuerdo se descarta cualquier edición a medias.
  return (
    <MemoryDetailBody
      key={memory.id}
      memory={memory}
      profileName={profileName}
      readOnly={readOnly}
      onDeleted={onDeleted}
    />
  )
}

function MemoryDetailBody({
  memory,
  profileName,
  readOnly,
  onDeleted,
}: MemoryDetailProps & { memory: Memory }) {
  const [mode, setMode] = useState<Mode>('view')
  const [content, setContent] = useState(memory.content)
  const [importance, setImportance] = useState(String(memory.importance))
  const [reason, setReason] = useState('')
  const [consentTarget, setConsentTarget] = useState<ConsentTarget | null>(null)
  const update = useUpdateMemory()
  const archive = useArchiveMemory()
  const remove = useDeleteMemory()

  const canApprove = memory.status === 'pending'
  const canArchive = memory.status === 'active' || memory.status === 'pending'
  const canDelete = memory.status !== 'deleted'

  const switchMode = (next: Mode) => {
    update.reset()
    archive.reset()
    remove.reset()
    setReason('')
    setContent(memory.content)
    setImportance(String(memory.importance))
    setMode(next)
  }

  const handleEdit = (event: FormEvent) => {
    event.preventDefault()
    const parsedImportance = Number.parseFloat(importance)
    update.mutate(
      {
        id: memory.id,
        body: {
          content: content.trim() !== memory.content ? content.trim() : undefined,
          importance:
            Number.isFinite(parsedImportance) && parsedImportance !== memory.importance
              ? parsedImportance
              : undefined,
          change_reason: reason.trim() || null,
        },
      },
      { onSuccess: () => setMode('view') },
    )
  }

  const handleArchive = (event: FormEvent) => {
    event.preventDefault()
    archive.mutate(
      { id: memory.id, reason: reason.trim() || null },
      { onSuccess: () => setMode('view') },
    )
  }

  const handleDelete = () => {
    remove.mutate(memory.id, { onSuccess: onDeleted })
  }

  const editChanged =
    content.trim() !== '' &&
    (content.trim() !== memory.content || Number.parseFloat(importance) !== memory.importance)

  return (
    <aside className="flex flex-col gap-4 rounded-xl border border-border bg-surface p-5 text-sm">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`${chipClass} ${STATUS_TONE[memory.status]}`}>{STATUS_LABEL[memory.status]}</span>
          <span className="font-mono text-xs text-muted">{memory.category}</span>
        </div>
        <p className="mt-2">{memory.content}</p>
      </div>

      <dl>
        <Row label="Perfil">
          <span className="inline-flex items-center gap-2">
            <span
              className="size-2.5 rounded-full"
              style={{ background: profileColor(memory.profile_id) }}
              aria-hidden="true"
            />
            {profileName(memory.profile_id)}
          </span>
        </Row>
        <Row label="Clave canónica">
          <span className="font-mono text-xs">{memory.canonical_key ?? '—'}</span>
        </Row>
        <Row label="Valor">{formatValue(memory.value)}</Row>
        <Row label="Tipo">{KIND_LABEL[memory.kind]}</Row>
        <Row label="Ámbito">{SCOPE_LABEL[memory.scope]}</Row>
        <Row label="Sensibilidad">{SENSITIVITY_LABEL[memory.sensitivity]}</Row>
        <Row label="Consentimiento">
          <span className="font-mono text-xs">{memory.consent_status}</span>
        </Row>
        <Row label="Importancia">{formatScore(memory.importance)}</Row>
        <Row label="Confianza">{formatScore(memory.confidence)}</Row>
        <Row label="Fuente">
          <span className="font-mono text-xs">{memory.source}</span>
        </Row>
        <Row label="Accesos">{memory.access_count ?? 0}</Row>
        <Row label="Creado">{formatDate(memory.created_at)}</Row>
        <Row label="Actualizado">{formatDate(memory.updated_at)}</Row>
        <Row label="Último acceso">{formatDate(memory.last_accessed_at)}</Row>
        <Row label="Expira">{formatDate(memory.expires_at)}</Row>
      </dl>

      {readOnly ? (
        <p className="text-xs text-warn">
          Dato de demo: editar, archivar y eliminar necesitan el backend.
        </p>
      ) : (
        <>
          {mode === 'view' && canApprove && (
            <div className="flex flex-col gap-2 rounded-lg border border-warn/40 bg-warn/10 px-3 py-2.5">
              <p className="text-xs">
                Este recuerdo está pendiente
                {memory.consent_status === 'pending' ? ' de consentimiento' : ' de aprobación'}: no se
                recupera hasta que lo apruebes.
              </p>
              <button
                type="button"
                onClick={() =>
                  setConsentTarget({
                    memoryId: memory.id,
                    summary: memory.content,
                    category: memory.category,
                    profileName: profileName(memory.profile_id),
                    sensitivity: memory.sensitivity,
                  })
                }
                className={`${primaryButton} self-start`}
              >
                {memory.sensitivity !== 'normal' ? 'Revisar consentimiento' : 'Revisar y aprobar'}
              </button>
            </div>
          )}

          {mode === 'view' && (
            <div className="flex flex-wrap gap-2">
              <button type="button" onClick={() => switchMode('edit')} className={secondaryButton}>
                Editar
              </button>
              {canArchive && (
                <button type="button" onClick={() => switchMode('archive')} className={secondaryButton}>
                  Archivar
                </button>
              )}
              {canDelete && (
                <button type="button" onClick={() => switchMode('delete')} className={dangerButton}>
                  Eliminar
                </button>
              )}
            </div>
          )}

          {mode === 'edit' && (
            <form onSubmit={handleEdit} className="flex flex-col gap-3 border-t border-border pt-4">
              <p className="font-medium">Editar recuerdo</p>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="edit-content" className={labelClass}>Contenido</label>
                <textarea
                  id="edit-content"
                  rows={3}
                  maxLength={2000}
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  className={`${fieldClass} resize-y`}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="edit-importance" className={labelClass}>Importancia (0–1)</label>
                <input
                  id="edit-importance"
                  type="number"
                  min={0}
                  max={1}
                  step={0.01}
                  value={importance}
                  onChange={(event) => setImportance(event.target.value)}
                  className={`${fieldClass} w-28`}
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="edit-reason" className={labelClass}>Motivo del cambio (queda en el historial)</label>
                <input
                  id="edit-reason"
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  className={fieldClass}
                />
              </div>
              <ApiErrorNotice error={update.error} action="guardar el cambio" />
              <div className="flex gap-2">
                <button type="submit" disabled={!editChanged || update.isPending} className={primaryButton}>
                  {update.isPending ? 'Guardando…' : 'Guardar'}
                </button>
                <button type="button" onClick={() => switchMode('view')} className={secondaryButton}>
                  Cancelar
                </button>
              </div>
            </form>
          )}

          {mode === 'archive' && (
            <form onSubmit={handleArchive} className="flex flex-col gap-3 border-t border-border pt-4">
              <p className="font-medium">Archivar recuerdo</p>
              <p className="text-xs text-muted">
                Deja de aparecer en las recuperaciones normales, pero se conserva en el historial.
              </p>
              <div className="flex flex-col gap-1.5">
                <label htmlFor="archive-reason" className={labelClass}>Motivo (opcional)</label>
                <input
                  id="archive-reason"
                  maxLength={500}
                  value={reason}
                  onChange={(event) => setReason(event.target.value)}
                  className={fieldClass}
                />
              </div>
              <ApiErrorNotice error={archive.error} action="archivar el recuerdo" />
              <div className="flex gap-2">
                <button type="submit" disabled={archive.isPending} className={primaryButton}>
                  {archive.isPending ? 'Archivando…' : 'Archivar'}
                </button>
                <button type="button" onClick={() => switchMode('view')} className={secondaryButton}>
                  Cancelar
                </button>
              </div>
            </form>
          )}

          {mode === 'delete' && (
            <div className="flex flex-col gap-3 border-t border-border pt-4">
              <p className="font-medium text-danger">¿Eliminar este recuerdo?</p>
              <p className="text-xs text-muted">
                Es un borrado definitivo y no se puede deshacer. Si solo quieres que deje de
                recuperarse, usa Archivar.
              </p>
              <ApiErrorNotice error={remove.error} action="eliminar el recuerdo" />
              <div className="flex gap-2">
                <button type="button" onClick={handleDelete} disabled={remove.isPending} className={dangerButton}>
                  {remove.isPending ? 'Eliminando…' : 'Sí, eliminar'}
                </button>
                <button type="button" onClick={() => switchMode('view')} className={secondaryButton}>
                  Cancelar
                </button>
              </div>
            </div>
          )}
        </>
      )}

      <ConsentDialog
        target={consentTarget}
        onClose={() => setConsentTarget(null)}
        // La lista se recarga sola (useApproveMemory invalida 'memories').
        onApproved={() => undefined}
      />

      <div className="border-t border-border pt-4">
        <p className="mb-2 font-medium">Historial de versiones</p>
        {readOnly ? (
          <p className="text-xs text-muted">El historial lo guarda el backend; no está disponible en modo demo.</p>
        ) : (
          <MemoryVersions memoryId={memory.id} />
        )}
      </div>
    </aside>
  )
}
