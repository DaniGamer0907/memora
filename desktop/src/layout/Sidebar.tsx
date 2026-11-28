import { NavLink } from 'react-router-dom'
import { NAV_ITEMS } from '../router.tsx'
import Icon from './Icon.tsx'

export default function Sidebar() {
  return (
    // Por debajo de lg (1024 px) la barra se reduce a una columna de iconos.
    <aside className="flex w-16 shrink-0 flex-col border-r border-border bg-surface lg:w-60">
      <div className="flex items-center justify-center gap-3 px-3 pt-6 pb-5 lg:justify-start lg:px-5">
        <img src="/favicon.svg" alt="" className="size-9" />
        <div className="hidden leading-tight lg:block">
          <p className="text-lg font-semibold tracking-wide">MEMORA</p>
          <p className="text-xs text-muted">Desktop</p>
        </div>
      </div>
      <p className="hidden px-5 pb-5 text-xs text-muted lg:block">Memoria adaptativa para agentes de IA</p>

      <nav aria-label="Navegación principal" className="flex flex-col gap-1 border-t border-border px-2 pt-4 lg:px-3">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.path}
            to={item.path}
            title={item.label}
            className={({ isActive }) =>
              `flex items-center justify-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors lg:justify-start ${
                isActive
                  ? 'bg-accent-soft font-medium text-text'
                  : 'text-muted hover:bg-surface-2 hover:text-text'
              }`
            }
          >
            <Icon name={item.icon} />
            <span className="sr-only lg:not-sr-only">{item.label}</span>
          </NavLink>
        ))}
      </nav>

    </aside>
  )
}
