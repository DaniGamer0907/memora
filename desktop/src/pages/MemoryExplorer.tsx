import { useDeferredValue, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { MemoryFilters } from '../api/client.ts'
import { useMemories, useProfiles } from '../api/hooks.ts'
import type { MemoryKind, MemoryScope, MemoryStatus } from '../api/models.ts'
import ApiErrorNotice from '../components/ApiErrorNotice.tsx'
import IngestForm from '../components/ingest/IngestForm.tsx'
import MemoryDetail from '../components/memories/MemoryDetail.tsx'
import MemoryList from '../components/memories/MemoryList.tsx'
import MockBadge from '../components/MockBadge.tsx'
import PageHeader from '../components/PageHeader.tsx'
import ProfileSelect from '../components/ProfileSelect.tsx'
import RetrievePlayground from '../components/retrieve/RetrievePlayground.tsx'
import {
  KIND_LABEL,
  KIND_OPTIONS,
  SCOPE_LABEL,
  SCOPE_OPTIONS,
  STATUS_LABEL,
  STATUS_OPTIONS,
} from '../lib/memory.ts'
import { fieldClass, labelClass, secondaryButton } from '../lib/ui.ts'

const TABS = [
  { id: 'memories', label: 'Recuerdos' },
  { id: 'ingest', label: 'Ingestar' },
  { id: 'retrieve', label: 'Consultar' },
] as const

type TabId = (typeof TABS)[number]['id']

const isTab = (value: string | null): value is TabId => TABS.some((tab) => tab.id === value)

type SelectFilterProps<T extends string> = {
  id: string
  label: string
  value: T | ''
  options: readonly T[]
  labels: Record<T, string>
  onChange: (value: T | '') => void
}

function SelectFilter<T extends string>({ id, label, value, options, labels, onChange }: SelectFilterProps<T>) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className={labelClass}>{label}</label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value as T | '')}
        className={fieldClass}
      >
        <option value="">Todos</option>
        {options.map((option) => (
          <option key={option} value={option}>{labels[option]}</option>
        ))}
      </select>
    </div>
  )
}

type UrlSelection = {
  /** ?memory=<id>: recuerdo preseleccionado (p. ej. desde el grafo). */
  memory: string | null
  /** ?q=<texto>: búsqueda en el contenido (búsqueda global, D-008). */
  q: string | null
  /** ?profile=<id>: filtro por perfil (búsqueda global, D-008). */
  profile: string | null
}

function MemoriesTab({ url }: { url: UrlSelection }) {
  const { profiles } = useProfiles()
  const [profileId, setProfileId] = useState(url.profile ?? '')
  const [status, setStatus] = useState<MemoryStatus | ''>('')
  const [kind, setKind] = useState<MemoryKind | ''>('')
  const [scope, setScope] = useState<MemoryScope | ''>('')
  const [category, setCategory] = useState('')
  const [search, setSearch] = useState(url.q ?? '')
  const [selectedId, setSelectedId] = useState<string | null>(url.memory)
  // Si la URL cambia sin desmontar la pestaña (p. ej. otra búsqueda global), el
  // estado la sigue. Ajuste durante el render, sin efecto.
  const urlKey = `${url.memory}|${url.q}|${url.profile}`
  const [lastUrlKey, setLastUrlKey] = useState(urlKey)
  if (urlKey !== lastUrlKey) {
    setLastUrlKey(urlKey)
    setSelectedId(url.memory)
    if (url.q !== null) setSearch(url.q)
    if (url.profile !== null) setProfileId(url.profile)
  }
  // Evita una petición por cada tecla en los campos de texto.
  const deferredSearch = useDeferredValue(search.trim())
  const deferredCategory = useDeferredValue(category.trim())

  const filters: MemoryFilters = {
    profile_id: profileId || undefined,
    status: status || undefined,
    kind: kind || undefined,
    scope: scope || undefined,
    category: deferredCategory || undefined,
    q: deferredSearch || undefined,
    limit: 100,
  }
  const result = useMemories(filters)
  const selected = result.memories.find((memory) => memory.id === selectedId) ?? null
  const profileName = (id: string) => profiles.find((p) => p.id === id)?.name ?? id

  const hasFilters = profileId || status || kind || scope || category || search
  const clearFilters = () => {
    setProfileId('')
    setStatus('')
    setKind('')
    setScope('')
    setCategory('')
    setSearch('')
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-3 rounded-xl border border-border bg-surface p-4 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
        <div className="flex flex-col gap-1.5 sm:col-span-2 lg:col-span-3 2xl:col-span-2">
          <label htmlFor="filter-q" className={labelClass}>Buscar en el contenido</label>
          <input
            id="filter-q"
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="p. ej. presupuesto"
            className={fieldClass}
          />
        </div>
        <ProfileSelect
          id="filter-profile"
          label="Perfil"
          profiles={profiles}
          value={profileId}
          onChange={setProfileId}
          emptyLabel="Todos"
        />
        <SelectFilter id="filter-status" label="Estado" value={status} options={STATUS_OPTIONS} labels={STATUS_LABEL} onChange={setStatus} />
        <SelectFilter id="filter-kind" label="Tipo" value={kind} options={KIND_OPTIONS} labels={KIND_LABEL} onChange={setKind} />
        <SelectFilter id="filter-scope" label="Ámbito" value={scope} options={SCOPE_OPTIONS} labels={SCOPE_LABEL} onChange={setScope} />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="filter-category" className={labelClass}>Categoría</label>
          <input
            id="filter-category"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            placeholder="p. ej. travel_budget"
            className={`${fieldClass} font-mono`}
          />
        </div>
        <div className="flex items-end gap-3 sm:col-span-2 lg:col-span-3 2xl:col-span-6">
          <p className="text-xs text-muted">
            {result.isLoading ? 'Cargando…' : `${result.total} recuerdo${result.total === 1 ? '' : 's'}`}
            {result.isFetching && !result.isLoading && ' · actualizando…'}
          </p>
          {hasFilters && (
            <button type="button" onClick={clearFilters} className="cursor-pointer text-xs text-accent underline">
              Quitar filtros
            </button>
          )}
          <button type="button" onClick={result.refetch} className={`${secondaryButton} ml-auto py-1 text-xs`}>
            Recargar
          </button>
        </div>
      </div>

      {result.isMock && (
        <p className="text-sm text-muted">
          El backend no responde: se muestran los recuerdos de ejemplo (solo lectura).{' '}
          <button type="button" onClick={result.refetch} className="cursor-pointer text-accent underline">
            Reintentar
          </button>
        </p>
      )}

      <ApiErrorNotice error={result.error} action="listar los recuerdos" onRetry={result.refetch} />

      {!result.error && !result.isLoading && (
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
          <MemoryList
            memories={result.memories}
            profiles={profiles}
            selectedId={selectedId}
            onSelect={setSelectedId}
          />
          <MemoryDetail
            memory={selected}
            profileName={profileName}
            readOnly={result.isMock}
            onDeleted={() => setSelectedId(null)}
          />
        </div>
      )}
    </div>
  )
}

export default function MemoryExplorer() {
  const [searchParams, setSearchParams] = useSearchParams()
  const tabParam = searchParams.get('tab')
  const tab: TabId = isTab(tabParam) ? tabParam : 'memories'
  const { profiles, isMock: profilesAreMock } = useProfiles()
  // Perfil compartido entre Ingestar y Consultar, como en la demo de docs/07.
  const [activeProfileId, setActiveProfileId] = useState('')
  const profileId = activeProfileId || profiles[0]?.id || ''

  // Backend caído ⇒ perfiles y recuerdos vienen de mocks en todas las pestañas.
  const showMockBadge = profilesAreMock

  return (
    <section>
      <PageHeader
        title="Memory Explorer"
        description="Buscar, filtrar, editar, archivar y eliminar recuerdos; ingestar mensajes y probar consultas libres por perfil."
        aside={showMockBadge ? <MockBadge /> : undefined}
      />

      <div role="tablist" aria-label="Secciones de Memory Explorer" className="mb-5 flex gap-1 border-b border-border">
        {TABS.map((item) => {
          const active = item.id === tab
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              id={`tab-${item.id}`}
              aria-selected={active}
              aria-controls={`panel-${item.id}`}
              onClick={() => setSearchParams(item.id === 'memories' ? {} : { tab: item.id })}
              className={`-mb-px cursor-pointer border-b-2 px-4 py-2 text-sm transition-colors ${
                active ? 'border-accent font-medium text-text' : 'border-transparent text-muted hover:text-text'
              }`}
            >
              {item.label}
            </button>
          )
        })}
      </div>

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`}>
        {tab === 'memories' && (
          <MemoriesTab
            url={{
              memory: searchParams.get('memory'),
              q: searchParams.get('q'),
              profile: searchParams.get('profile'),
            }}
          />
        )}
        {tab === 'ingest' && (
          <IngestForm
            profiles={profiles}
            profileId={profileId}
            onProfileChange={setActiveProfileId}
            backendDown={profilesAreMock}
          />
        )}
        {tab === 'retrieve' && (
          <RetrievePlayground
            profiles={profiles}
            profileId={profileId}
            onProfileChange={setActiveProfileId}
            backendDown={profilesAreMock}
          />
        )}
      </div>
    </section>
  )
}
