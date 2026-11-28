# MEMORA Desktop — frontend

React 19 + TypeScript + Vite + Tailwind CSS v4 (`@tailwindcss/vite`, sin `tailwind.config`),
TanStack Query y React Flow (`@xyflow/react` v12). Tauri se añade en el Sprint 6 (`src-tauri/`).

## Arranque (PowerShell)

```powershell
cd desktop
npm install
Copy-Item .env.example .env.local   # opcional: solo si el backend no está en 127.0.0.1:8765
npm run dev                         # http://127.0.0.1:5173
```

| Script | Qué hace |
|---|---|
| `npm run dev` | Servidor de desarrollo en `http://127.0.0.1:5173` |
| `npm run build` | Typecheck (`tsc -b`) + build de producción en `dist/` |
| `npm run typecheck` | Solo typecheck |
| `npm run lint` | oxlint |
| `npm test` | Tests con Vitest + Testing Library (jsdom, `fetch` simulado); `npm run test:watch` en modo interactivo |
| `npm run gen:types` | Regenera `src/api/types.ts` desde `http://127.0.0.1:8765/openapi.json` (backend arrancado) |

## Backend y datos de demo

- La URL del backend sale de `VITE_API_BASE_URL` (por defecto `http://127.0.0.1:8765`).
- El backend debe permitir por CORS el origen `http://127.0.0.1:5173`.
- Si el backend no responde, las pantallas que lo soportan usan `src/api/mocks.ts`
  (derivado de `examples/*.json`) y muestran la etiqueta **Datos de demo / mock**.
  Un error HTTP del backend se muestra como error, no se tapa con mocks.
- `src/api/types.ts` es **provisional** (escrito a mano) hasta ejecutar `npm run gen:types`.
  Los alias que usa la app están en `src/api/models.ts`.

## Estructura

```
src/
├─ main.tsx  App.tsx  router.tsx   # router.tsx define las 7 rutas y NAV_ITEMS
├─ api/                            # client.ts, hooks.ts, types.ts, models.ts, mocks.ts
├─ layout/                         # AppLayout, Sidebar, TopBar, HealthBadge, Icon
├─ pages/                          # un componente por ruta
├─ components/graph/               # MemoryNode, WeightedEdge, Legend, NodeDetailPanel
└─ lib/                            # colors.ts (color por perfil), graph.ts (tamaño/grosor)
```
