import { useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { useProfiles } from '../api/hooks.ts'
import { buildSuggestions, type SearchSuggestion } from '../lib/search.ts'
import { NAV_ITEMS } from '../router.tsx'

const KIND_LABEL: Record<SearchSuggestion['kind'], string> = {
  memories: 'Recuerdos',
  screen: 'Pantalla',
  profile: 'Perfil',
}

/**
 * Búsqueda global de la barra superior (D-008). Enter busca en los recuerdos;
 * las flechas eligen una pantalla o un perfil. Patrón combobox de WAI-ARIA.
 */
export default function GlobalSearch() {
  const navigate = useNavigate()
  const { profiles } = useProfiles()
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)
  const listId = useId()

  const suggestions = useMemo(() => buildSuggestions(query, NAV_ITEMS, profiles), [query, profiles])
  const expanded = open && suggestions.length > 0
  const activeIndex = Math.min(active, Math.max(suggestions.length - 1, 0))

  const choose = (suggestion: SearchSuggestion | undefined) => {
    if (!suggestion) return
    navigate(suggestion.to)
    setQuery('')
    setOpen(false)
    inputRef.current?.blur()
  }

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown' && suggestions.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((activeIndex + 1) % suggestions.length)
    } else if (event.key === 'ArrowUp' && suggestions.length > 0) {
      event.preventDefault()
      setOpen(true)
      setActive((activeIndex - 1 + suggestions.length) % suggestions.length)
    } else if (event.key === 'Enter') {
      event.preventDefault()
      choose(suggestions[activeIndex])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  return (
    <div className="relative min-w-40 flex-1 md:max-w-md">
      <input
        ref={inputRef}
        type="search"
        role="combobox"
        aria-label="Búsqueda global"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={expanded ? `${listId}-${activeIndex}` : undefined}
        value={query}
        placeholder="Buscar recuerdos, pantallas o perfiles…"
        onChange={(event) => {
          setQuery(event.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        // Retraso para que el clic en una sugerencia llegue antes de cerrar la lista.
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={handleKeyDown}
        className="w-full rounded-lg border border-border bg-surface px-3 py-1.5 text-sm text-text placeholder:text-muted"
      />
      {expanded && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Sugerencias"
          className="absolute top-full right-0 left-0 z-20 mt-1 overflow-hidden rounded-lg border border-border bg-surface-2 py-1 shadow-xl"
        >
          {suggestions.map((suggestion, index) => (
            <li
              key={suggestion.id}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === activeIndex}
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setActive(index)}
              onClick={() => choose(suggestion)}
              className={`flex cursor-pointer items-baseline justify-between gap-3 px-3 py-2 text-sm ${
                index === activeIndex ? 'bg-accent-soft' : ''
              }`}
            >
              <span className="truncate">{suggestion.label}</span>
              <span className="shrink-0 text-xs text-muted">{KIND_LABEL[suggestion.kind]}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
