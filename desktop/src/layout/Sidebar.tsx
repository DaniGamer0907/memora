import { NavLink } from 'react-router-dom'
import { NAV_ITEMS } from '../router.tsx'
import Icon from './Icon.tsx'

export default function Sidebar() {
  return (
    <aside className="flex w-60 shrink-0 flex-col border-r border-border bg-surface">
      <div className="flex items-center gap-3 px-5 pt-6 pb-5">
        <img src="/favicon.svg" alt="" className="size-9" />
        <div className="leading-tight">
          <p className="text-lg font-semibold tracking-wide">MEMORA</p>
          <p className="text-xs text-muted">Desktop</p>
        </div>
      </div>
      <p className="px-5 pb-5 text-xs text-muted">Memoria adaptativa para agentes de IA</p>

      <nav aria-label="Navegación principal" className="flex flex-col gap-1 border-t border-border px-3 pt-4">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                isActive
                  ? 'bg-accent-soft font-medium text-text'
                  : 'text-muted hover:bg-surface-2 hover:text-text'
              }`
            }
          >
            <Icon name={item.icon} />
            {item.label}
          </NavLink>
        ))}
      </nav>

      <p className="mt-auto px-5 py-4 text-xs text-muted">Sprint 0 · scaffold</p>
    </aside>
  )
}
