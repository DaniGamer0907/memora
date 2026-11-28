import type { AgentProfile } from '../api/models.ts'
import { fieldClass, labelClass } from '../lib/ui.ts'

type ProfileSelectProps = {
  id: string
  label: string
  profiles: AgentProfile[]
  value: string
  onChange: (profileId: string) => void
  /** Texto de la opción vacía; si se omite, hay que elegir un perfil. */
  emptyLabel?: string
  disabled?: boolean
}

export default function ProfileSelect({
  id,
  label,
  profiles,
  value,
  onChange,
  emptyLabel,
  disabled,
}: ProfileSelectProps) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
        className={fieldClass}
      >
        {emptyLabel !== undefined && <option value="">{emptyLabel}</option>}
        {emptyLabel === undefined && value === '' && (
          <option value="" disabled>
            Elige un perfil
          </option>
        )}
        {profiles.map((profile) => (
          <option key={profile.id} value={profile.id}>
            {profile.name}
          </option>
        ))}
      </select>
    </div>
  )
}
