import { Suspense } from 'react'
import { Outlet } from 'react-router-dom'
import Sidebar from './Sidebar.tsx'
import TopBar from './TopBar.tsx'

export default function AppLayout() {
  return (
    <div className="flex h-full">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar />
        <main className="min-h-0 flex-1 overflow-auto p-4 lg:p-6">
          <Suspense fallback={<p className="text-sm text-muted">Cargando pantalla…</p>}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  )
}
