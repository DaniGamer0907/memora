import { useLocation } from 'react-router-dom'
import { NAV_ITEMS } from '../router.tsx'
import GlobalSearch from './GlobalSearch.tsx'
import HealthBadge from './HealthBadge.tsx'

export default function TopBar() {
  const { pathname } = useLocation()
  const current = NAV_ITEMS.find((item) => pathname.startsWith(item.path))

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b border-border px-4 lg:px-6">
      <p className="hidden shrink-0 text-sm text-muted md:block">
        MEMORA <span aria-hidden="true">/</span>{' '}
        <span className="text-text">{current?.label ?? ''}</span>
      </p>
      <GlobalSearch />
      <HealthBadge />
    </header>
  )
}
