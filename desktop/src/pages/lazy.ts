import { lazy } from 'react'

// Cada pantalla se carga al visitarla: React Flow (el grueso del bundle) solo
// se descarga al abrir Memory Graph. AppLayout pone el <Suspense>.
export const Overview = lazy(() => import('./Overview.tsx'))
export const MemoryGraph = lazy(() => import('./MemoryGraph.tsx'))
export const AgentProfiles = lazy(() => import('./AgentProfiles.tsx'))
export const MemoryExplorer = lazy(() => import('./MemoryExplorer.tsx'))
export const Models = lazy(() => import('./Models.tsx'))
export const Benchmarks = lazy(() => import('./Benchmarks.tsx'))
export const Settings = lazy(() => import('./Settings.tsx'))
