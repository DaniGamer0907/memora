import { createBrowserRouter, Navigate } from 'react-router-dom'
import AppLayout from './layout/AppLayout.tsx'
import type { IconName } from './layout/Icon.tsx'
import AgentProfiles from './pages/AgentProfiles.tsx'
import Benchmarks from './pages/Benchmarks.tsx'
import MemoryExplorer from './pages/MemoryExplorer.tsx'
import MemoryGraph from './pages/MemoryGraph.tsx'
import Models from './pages/Models.tsx'
import Overview from './pages/Overview.tsx'
import Settings from './pages/Settings.tsx'

export type NavItem = {
  path: string
  label: string
  icon: IconName
}

// Orden y nombres de docs/02_PRODUCT_SPEC.md. Sidebar y TopBar leen de aquí.
export const NAV_ITEMS: NavItem[] = [
  { path: '/overview', label: 'Overview', icon: 'overview' },
  { path: '/graph', label: 'Memory Graph', icon: 'graph' },
  { path: '/profiles', label: 'Agent Profiles', icon: 'profiles' },
  { path: '/memories', label: 'Memory Explorer', icon: 'memories' },
  { path: '/models', label: 'Models', icon: 'models' },
  { path: '/benchmarks', label: 'Benchmarks', icon: 'benchmarks' },
  { path: '/settings', label: 'Settings', icon: 'settings' },
]

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/overview" replace /> },
      { path: 'overview', element: <Overview /> },
      { path: 'graph', element: <MemoryGraph /> },
      { path: 'profiles', element: <AgentProfiles /> },
      { path: 'memories', element: <MemoryExplorer /> },
      { path: 'models', element: <Models /> },
      { path: 'benchmarks', element: <Benchmarks /> },
      { path: 'settings', element: <Settings /> },
      { path: '*', element: <Navigate to="/overview" replace /> },
    ],
  },
])
