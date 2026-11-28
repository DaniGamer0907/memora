# 09 — Guía operativa de sprints para el equipo

Guía de trabajo para las 3 personas durante la hackathon. Desarrollo de **10:40 a 14:30**, congelación de código a las **14:15**, entrega en ByteArena antes de las **14:50**.

Esta guía no sustituye a la especificación: el *qué* está en `docs/01`–`08`; aquí está el *quién, cuándo y cómo se comprueba*.

## 1. Roles y propiedad de carpetas

| Persona | Rol | Carpetas que posee (solo esa persona las edita) |
|---|---|---|
| **P1** | Backend / memoria | `backend/src/memora/**` (salvo `providers/` y `benchmark/`), `backend/tests/`, `backend/pyproject.toml` |
| **P2** | Frontend / grafo | `desktop/src/**`, `desktop/package.json`, `desktop/vite.config.ts`, `desktop/index.html` |
| **P3** | Integración / evaluación / entrega | `backend/src/memora/providers/`, `backend/src/memora/benchmark/`, `scripts/`, `desktop/src-tauri/`, `benchmarks/`, `README.md`, `.gitignore`, `.env.example` |

Regla: si necesitas un cambio en una carpeta que no es tuya, se lo pides a su dueño. Así no hay conflictos de merge.

`docs/`, `examples/`, `assets/` y `prompts/` son la especificación: no se tocan, con una excepción. Si P3 necesita añadir relaciones o *ground truth* a `examples/demo_dataset.json` para el benchmark, lo avisa por el chat del equipo antes de hacerlo, porque P1 lo usa en sus tests.

## 2. Comandos del día a día

Todo se ejecuta desde la raíz del repo, en Windows PowerShell 5.1.

| Para qué | Comando |
|---|---|
| Preparar el entorno (venv + backend + frontend) | `.\scripts\setup.ps1` |
| Solo backend o solo frontend | `.\scripts\setup.ps1 -BackendOnly` / `-FrontendOnly` |
| Levantar backend y frontend, cada uno en su ventana, y comprobar `/health` | `.\scripts\dev.ps1` |
| Backend con recarga automática | `.\scripts\dev.ps1 -BackendOnly -Reload` |
| Tests del backend | `.\scripts\test.ps1` (acepta argumentos de pytest: `.\scripts\test.ps1 -k policy -x`) |
| Regenerar tipos del frontend desde el contrato | `cd desktop; npm run gen:types` (con el backend levantado) |
| Benchmark | `.\scripts\bench.ps1` — **placeholder hasta el Sprint 5**; hoy solo avisa y sale con código 1 |

Direcciones:

- Backend: `http://127.0.0.1:8765` (documentación interactiva en `/docs`, contrato en `/openapi.json`).
- Frontend: `http://localhost:5173`.
- Base de datos: `data/memora.sqlite3` (no se versiona).

Si PowerShell bloquea los scripts por la política de ejecución: `powershell -ExecutionPolicy Bypass -File .\scripts\dev.ps1`.

`dev.ps1` falla con un mensaje claro si el puerto 8765 lo ocupa un proceso que no es MEMORA, e indica cuál es. Ciérralo y vuelve a ejecutar.

## 3. Flujo de git

### Ramas

| Persona | Rama |
|---|---|
| P1 | `p1/backend` |
| P2 | `p2/frontend` |
| P3 | `p3/integracion` |

`main` siempre debe arrancar: `.\scripts\dev.ps1` levanta y `.\scripts\test.ps1` pasa.

### Arranque (una sola vez, minuto 0)

Una persona (P3) deja `main` con la base común y la sube. Las demás esperan a ese push antes de crear su rama.

```powershell
git checkout main
git pull
git checkout -b p1/backend      # cada quien con su rama
```

### Durante el sprint

Commits pequeños y frecuentes en tu rama. Mensajes con prefijo: `feat:`, `fix:`, `test:`, `chore:`, `docs:`.

```powershell
git add <archivos>
git commit -m "feat: ingest con extractor determinista"
git push -u origin p1/backend
```

### Cierre de sprint (merge a `main`)

Se hace al final de cada sprint, de uno en uno y en este orden: **P1 → P3 → P2**. El frontend va el último porque depende del contrato que publica P1.

```powershell
git checkout main
git pull
git merge --no-ff p1/backend
.\scripts\test.ps1              # debe quedar en verde antes de subir
git push
git checkout p1/backend
git merge main                  # tu rama vuelve a estar al día
```

Después de cada merge, los otros dos hacen `git checkout <su-rama>; git merge main`.

- Si `test.ps1` falla después del merge, **no se hace push**: lo arregla el dueño de la carpeta afectada.
- Un conflicto en una carpeta ajena lo resuelve su dueño, no quien hace el merge.
- No se usa `git push --force` sobre `main`.

### Quién cambia el contrato API

- **Solo P1** cambia el contrato: los modelos Pydantic de request/response y las rutas de `backend/src/memora/api/`. La fuente de verdad es `/openapi.json`.
- Cada cambio de contrato se **avisa por el chat del equipo** en el momento, indicando qué endpoint y qué campo cambian.
- Tras el aviso, P2 ejecuta `npm run gen:types` y arregla los errores de TypeScript. **`desktop/src/api/types.ts` no se edita a mano.**
- Si P2 o P3 necesitan un campo o un endpoint nuevo, se lo piden a P1. No lo simulan en el frontend ni lo añaden por su cuenta.
- La lista de endpoints de referencia está en `docs/06_DATA_MODEL_AND_API.md`.

## 4. Sprint 0 — Scaffold (10:40–10:55)

Objetivo: que a las 10:55 cada persona pueda trabajar sin esperar a las demás, y que las instalaciones largas (Rust y Build Tools) ya estén corriendo en segundo plano.

### Estado del equipo de referencia

Revisión de solo lectura hecha el 2026-11-28 en el portátil del repo. **Cada persona debe repetirla en su propia máquina** con los comandos de la columna "Cómo comprobarlo".

| Componente | Estado | Cómo comprobarlo |
|---|---|---|
| Git | Instalado (2.53.0.windows.1) | `git --version` |
| Python | Instalado (3.13.7) | `python --version` |
| Node / npm | Instalados (22.22.1 / 10.9.4) | `node -v; npm -v` |
| winget | Instalado (1.29.380) | `winget --version` |
| SQLite FTS5 | Disponible en el `sqlite3` de Python (SQLite 3.50.4) | ver comando más abajo |
| WebView2 Runtime | Instalado (158.0.4370.45) | ver comando más abajo |
| Rust (`rustc`, `cargo`, `rustup`) | **Falta** (ni en el PATH ni en `%USERPROFILE%\.cargo\bin`) | `rustc --version; cargo --version` |
| MSVC Build Tools (C++) | **Falta** (no hay `vswhere.exe`, ni Visual Studio, ni Windows SDK) | ver comando más abajo |
| Ollama | **Falta** (ni en el PATH, ni en `%LOCALAPPDATA%\Programs\Ollama`, ni en `Program Files`; no existe `%USERPROFILE%\.ollama`, así que no hay modelos; nada escucha en el puerto 11434) | `ollama --version; ollama list` |

Comandos de comprobación:

```powershell
# FTS5
python -c "import sqlite3;c=sqlite3.connect(':memory:');c.execute('create virtual table t using fts5(x)');print('FTS5 OK', sqlite3.sqlite_version)"

# WebView2 (imprime la versión si está instalado)
(Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}').pv

# Build Tools con el workload de C++ (imprime la ruta de instalación si está)
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
```

**Aviso sobre el puerto 8765.** En el portátil de referencia el puerto 8765 está ocupado ahora mismo por un servidor ajeno a MEMORA (`python -m http.server 8765` de otro proyecto, PID 17392 en el momento de la revisión). Hay que cerrarlo antes de levantar el backend. `dev.ps1` lo detecta y avisa.

### Instalación de lo que falta (P3)

Prerrequisitos de Windows según la documentación vigente de Tauri 2 (<https://v2.tauri.app/start/prerequisites/>): Microsoft C++ Build Tools con la opción **"Desktop development with C++"**, WebView2 (ya viene en Windows 10 1803 y posteriores, y en Windows 11) y Rust con el toolchain **MSVC**. Node.js solo hace falta por el frontend en JavaScript, y ya está.

Lanza las dos instalaciones en este orden, cada una en su terminal, y sigue trabajando mientras descargan.

**1. MSVC Build Tools (la más larga, lánzala primero).** Pide permisos de administrador (UAC).

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools --override "--passive --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

`Microsoft.VisualStudio.Workload.VCTools` es el identificador de Microsoft para "Desktop development with C++" en Build Tools. Alternativa oficial de la documentación de Tauri: descargar el instalador de <https://visualstudio.microsoft.com/visual-cpp-build-tools/> y marcar a mano "Desktop development with C++".

Tamaño y tiempo: son varios GB y depende de la red del evento. No tenemos una cifra medida, así que no planifiques con una. El portátil de referencia tiene 684 GB libres en `C:`, de modo que el disco no es el problema.

**2. Rust (rustup).** Comando de la documentación de Tauri:

```powershell
winget install --id Rustlang.Rustup
```

Después, **cierra y abre la terminal** (la documentación de Tauri avisa de que hace falta, y a veces reiniciar el sistema) y comprueba:

```powershell
rustc --version
cargo --version
rustup default stable-msvc      # deja MSVC como toolchain por defecto
rustup show                     # debe aparecer x86_64-pc-windows-msvc
```

Alternativa oficial: instalador `rustup-init.exe` de <https://www.rust-lang.org/tools/install>.

**3. Ollama (opcional, no bloquea nada).** El proveedor determinista es el camino principal de la demo y del benchmark. Instala Ollama solo si a las 12:35 el flujo E2E ya está estable.

```powershell
winget install --id Ollama.Ollama
# reabre la terminal
ollama pull qwen3:4b
ollama pull nomic-embed-text
ollama list
```

Los nombres de modelo son los de `.env.example`. No tenemos medido el tamaño de descarga de esos modelos; compruébalo con `ollama list` tras descargar.

**4. Solo si en S6 se genera un instalador MSI.** La documentación de Tauri indica que construir MSI requiere la característica opcional de Windows **VBSCRIPT** (Configuración → Aplicaciones → Características opcionales → Más características de Windows). El síntoma si falta es `failed to run light.exe`. Para la demo basta con el `.exe` o con el instalador NSIS, así que no hace falta activarla salvo que se pida MSI.

### Los primeros 15 minutos, persona por persona

| Minuto | P1 (backend) | P2 (frontend) | P3 (integración) |
|---|---|---|---|
| **0–3** | `git pull`, crea `p1/backend`. Repite la comprobación de entorno (Python, FTS5). | `git pull`, crea `p2/frontend`. Comprueba `node -v; npm -v`. | Sube la base común a `main` y avisa. Crea `p3/integracion`. Lanza la instalación de **Build Tools** (comando 1). |
| **3–8** | Scaffold de `backend/`: `pyproject.toml`, `main.py` con `create_app()`, `db/schema.sql`, `db/connection.py` con `init_db()`, router `/health`. | Scaffold de `desktop/` con Vite + React + TypeScript + Tailwind v4. Layout base: sidebar con las 7 secciones. | Lanza la instalación de **Rust** (comando 2) en otra terminal. Cierra lo que ocupe el puerto 8765. Ejecuta `.\scripts\setup.ps1` en cuanto existan `backend/` y `desktop/`. |
| **8–12** | Modelos Pydantic de request/response de todos los endpoints de `docs/06` (aunque devuelvan 501 o datos vacíos) para publicar `/openapi.json`. **Avisa al equipo cuando el contrato esté publicado.** | `src/api/client.ts` apuntando a `http://127.0.0.1:8765`, `HealthBadge` que consulta `/health`. Mocks para lo que aún no existe. | Prueba `.\scripts\dev.ps1` y `.\scripts\test.ps1`. Revisa `examples/demo_dataset.json`: ¿trae relaciones y *ground truth* suficientes para el benchmark? Anota lo que falte. |
| **12–15** | Un test mínimo (`/health` responde 200, `init_db` crea las tablas). Merge a `main`. | `npm run gen:types` contra el backend de P1. Merge a `main` después de P1. | Verifica el criterio de hecho de abajo en `main`. Comprueba cómo van las instalaciones (no las esperes). |

### Criterio de hecho de S0

- [ ] `.\scripts\setup.ps1` termina con "Setup terminado." en una máquina limpia.
- [ ] `.\scripts\dev.ps1` abre dos ventanas e imprime "Backend OK: /health respondio 200".
- [ ] `http://127.0.0.1:8765/openapi.json` lista los endpoints de `docs/06`.
- [ ] `http://localhost:5173` muestra el layout con las 7 secciones y el indicador de salud en verde.
- [ ] `.\scripts\test.ps1` termina con código 0 y al menos un test.
- [ ] Existe `data/memora.sqlite3` y `git status` no lo muestra.
- [ ] Las instalaciones de Build Tools y Rust están **lanzadas** (no hace falta que hayan terminado).
- [ ] Las tres ramas existen en el remoto.

## 5. Sprint 1 — Perfiles, ingesta y política (10:55–11:45)

| | Tareas | Archivos |
|---|---|---|
| **P1** | Seed de perfiles desde `examples/agent_profiles.json`. `GET/POST/PATCH /profiles`. `POST /memories/ingest` con el extractor determinista. Motor de política: allowlist, denylist, sensibilidad, consentimiento, scope y TTL. Guardado de los recuerdos aceptados. `POST /memories/{id}/approve` para el consentimiento. | `seed.py`, `repositories/`, `policy/engine.py`, `extraction/`, `ingestion/service.py`, `api/routers/profiles.py`, `api/routers/memories.py`, `tests/test_policy.py`, `tests/test_ingest.py` |
| **P2** | Pantalla Agent Profiles (lista y detalle de política). Formulario de ingesta con selector de perfil. Vista del resultado: candidatos, decisión de política por candidato y recuerdos guardados. Diálogo de consentimiento para datos sensibles. Trabaja con mocks hasta que P1 publique y luego conecta. | `desktop/src/pages/AgentProfiles.tsx`, `desktop/src/components/IngestForm.tsx`, `ConsentDialog.tsx`, `desktop/src/api/hooks.ts` |
| **P3** | Esqueleto de `ModelGateway` con el adaptador `deterministic`, etiquetado como proveedor de test. Completa relaciones y *ground truth* del dataset si faltan (avisando). Verifica que Rust y Build Tools terminaron (`rustc --version`, `vswhere`). Empieza la sección "Instalación en Windows" del `README.md`. | `backend/src/memora/providers/`, `examples/demo_dataset.json`, `README.md` |

**Criterio de hecho:**

- [ ] `GET /profiles` devuelve los perfiles del seed.
- [ ] Ingerir el mensaje de la demo (Medellín, presupuesto, carrera, alergia) con Travel Agent devuelve los candidatos con la decisión de política de cada uno.
- [ ] La alergia **no** se guarda sin consentimiento explícito, y solo puede guardarse en el perfil autorizado. Hay un test que lo cubre.
- [ ] El contenido bloqueado no aparece en la respuesta que llega al frontend.
- [ ] `.\scripts\test.ps1 -k "policy or ingest"` en verde.
- [ ] La pantalla de ingesta muestra candidatos y decisiones con datos reales del backend.

## 6. Sprint 2 — Update, retrieve y archivo (11:45–12:35)

| | Tareas | Archivos |
|---|---|---|
| **P1** | Versionado por `canonical_key`: el valor nuevo queda activo y el anterior pasa a historial. `POST /memories/retrieve` con filtros duros **antes** del ranking (perfil, consentimiento, vigencia, estado), score y explicación. Búsqueda léxica con FTS5. `POST /memories/{id}/archive`, `DELETE /memories/{id}`, `GET /memories/{id}/versions`, `GET /events`. Tests de los 9 escenarios de la demo. | `retrieval/filters.py`, `retrieval/lexical.py`, `retrieval/scoring.py`, `retrieval/service.py`, `lifecycle/service.py`, `repositories/versions.py`, `repositories/events.py`, `tests/test_update.py`, `test_retrieve.py`, `test_archive.py`, `test_persistence.py`, `test_demo_scenarios.py` |
| **P2** | Memory Explorer (lista con filtros, archivar, eliminar, historial de versiones). Playground de consulta libre: perfil + texto → recuperados con desglose de score y explicación, y bloqueados con el motivo. Actividad reciente desde `/events`. | `desktop/src/pages/MemoryExplorer.tsx`, `components/RetrievePlayground.tsx`, `components/ScoreBreakdown.tsx` |
| **P3** | Estrategias A y B del benchmark sobre el servicio de retrieval de P1. Definición de métricas en código (`metrics.py`), con la decisión de denominador de Precision@K documentada. Prueba manual de la secuencia de la demo (`docs/07`) y lista de fallos para P1 y P2. | `backend/src/memora/benchmark/strategies.py`, `benchmark/metrics.py` |

**Criterio de hecho:**

- [ ] Travel recupera ciudad y presupuesto, y no recupera carrera ni alergia.
- [ ] Tutor recupera la carrera, y no recupera presupuesto ni alergia.
- [ ] Cambiar el presupuesto deja un solo valor activo y el anterior en `/memories/{id}/versions`.
- [ ] Un recuerdo archivado no vuelve a aparecer en `/memories/retrieve`.
- [ ] Parar el backend, volver a levantarlo y repetir una consulta devuelve los mismos recuerdos.
- [ ] `.\scripts\test.ps1 tests\test_demo_scenarios.py` en verde.
- [ ] El playground acepta una consulta nueva escrita a mano y muestra el resultado real.

**Punto de control a las 12:35.** Si este sprint no está cerrado, aplica los cortes de alcance de la sección 11 antes de seguir.

## 7. Sprint 3 — Grafo y proveedores (12:35–12:55)

| | Tareas | Archivos |
|---|---|---|
| **P1** | `GET /graph` con nodos y aristas reales de SQLite, filtrado por perfil y respetando los filtros duros. Importancia del nodo que no dependa solo de la frecuencia de acceso. Refuerzo de aristas por co-uso pertinente. | `graph/builder.py`, `graph/reinforcement.py`, `repositories/relations.py`, `api/routers/graph.py` |
| **P2** | Empieza Memory Graph con React Flow: nodo y arista personalizados. Sigue en S4. | `desktop/src/pages/MemoryGraph.tsx`, `components/graph/` |
| **P3** | Seed de relaciones desde el dataset. Adaptador Ollama, `GET /providers` y `POST /providers/test`. Si Ollama no está instalado, `/providers/test` debe responder "no disponible" sin romper nada. Estrategia C del benchmark (expansión por grafo). | `backend/src/memora/providers/ollama.py`, `providers/gateway.py`, `benchmark/strategies.py` |

**Criterio de hecho:**

- [ ] `GET /graph?profile_id=...` devuelve nodos y aristas que existen en la base de datos (se comprueba contra `GET /memories`).
- [ ] Un perfil no ve en el grafo nodos que no puede recuperar.
- [ ] `POST /providers/test` responde de forma controlada con Ollama instalado y sin él.
- [ ] El proveedor determinista aparece etiquetado como test/determinista, no como IA real.

## 8. Sprint 4 — UI (12:50–13:30)

Se solapa cinco minutos con S3 a propósito: P2 arranca mientras P1 y P3 cierran.

| | Tareas | Archivos |
|---|---|---|
| **P1** | Soporte a P2: corrige lo que la UI destape en el backend. Sin funcionalidades nuevas. | `backend/src/memora/**` |
| **P2** | Las 7 pantallas navegables: Overview, Memory Graph, Agent Profiles, Memory Explorer, Models, Benchmarks y Settings (mínima). Memory Graph completo: tamaño de nodo según importancia, grosor de arista según peso, color por categoría o perfil, selección, panel de detalle, filtro por perfil y leyenda visible. Models: proveedor, endpoint, modelo, rol, estado y botón de test; las API keys no se muestran en claro. La UI distingue los datos de demo. | `desktop/src/pages/**`, `desktop/src/components/**`, `desktop/src/layout/**` |
| **P3** | Runner del benchmark (se adelanta a S5). Prueba la UI como lo haría un juez y pasa la lista de fallos a P2. | `backend/src/memora/benchmark/runner.py` |

**Criterio de hecho:**

- [ ] Las 7 secciones abren sin errores en la consola del navegador.
- [ ] En Memory Graph, al pulsar un nodo, el panel muestra contenido, perfil, tipo, importancia, confianza, vigencia, estado y relacionados.
- [ ] Cambiar el filtro de perfil cambia los nodos visibles.
- [ ] La leyenda explica el tamaño y el grosor.
- [ ] Ninguna pantalla muestra cifras escritas a mano: todo sale del backend o aparece como "sin datos".
- [ ] `cd desktop; npm run build` termina sin errores.

## 9. Sprint 5 — Benchmark (13:25–13:55)

| | Tareas | Archivos |
|---|---|---|
| **P1** | `POST /benchmarks/run` que llama al runner. Corrección de fallos. | `api/routers/benchmarks.py` |
| **P2** | Pantalla Benchmarks: lanza la ejecución y muestra la tabla A/B/C con los resultados que devuelve el backend, junto con hardware, proveedor, fecha y tamaño del dataset. | `desktop/src/pages/Benchmarks.tsx` |
| **P3** | Runner A/B/C con el mismo dataset y las mismas consultas en los tres modos. Métricas: Precision@K, Recall@K, Irrelevant Memory Rate, Update Accuracy, Persistence Success y latencia. Exporta JSON y CSV a `benchmarks/results/` con hardware, proveedor, modelo, fecha, comando y tamaño del dataset. **Sustituye el placeholder de `scripts/bench.ps1`** por la llamada real. | `backend/src/memora/benchmark/runner.py`, `scripts/bench.ps1`, `benchmarks/results/` |

**Criterio de hecho:**

- [ ] `.\scripts\bench.ps1` termina con código 0 y crea un JSON y un CSV nuevos en `benchmarks/results/`.
- [ ] El archivo de resultados incluye hardware, proveedor, modelo, fecha, comando y tamaño del dataset.
- [ ] Ejecutarlo dos veces con el extractor determinista da las mismas métricas de calidad (la latencia puede variar).
- [ ] El dataset incluye casos en los que el recuerdo relevante no se encuentra.
- [ ] La pantalla Benchmarks muestra exactamente los valores del archivo generado.
- [ ] Ninguna métrica aparece en el README, en la UI o en el pitch si no viene de una ejecución. Si B y C dan lo mismo, se reporta tal cual.

## 10. Sprint 6 — Empaquetado y entrega (13:55–14:30)

| | Tareas | Archivos |
|---|---|---|
| **P1** | Sin funcionalidades nuevas. Solo fallos que rompan la demo. `.\scripts\test.ps1` en verde sobre `main`. | — |
| **P2** | Pulido mínimo de lo que se ve en la demo. Capturas o vídeo de respaldo. | `desktop/src/**` |
| **P3** | Empaquetado con Tauri (planes A/B/C de abajo). README con instalación y ejecución exactas en Windows. Congela el código a las 14:15, hace commit y tag, y completa la entrega en ByteArena. | `desktop/src-tauri/`, `scripts/build-sidecar.ps1`, `README.md` |

Planes de empaquetado, en orden. **Límite: si a las 14:05 el plan A no compila, se pasa al C sin discutir.**

- **Plan A:** backend como sidecar. PyInstaller genera `memora-backend.exe` y Tauri lo arranca (`externalBin`) en `127.0.0.1:8765` con comprobación de salud.
- **Plan B:** Tauri lanza `python -m uvicorn memora.main:app` desde el venv.
- **Plan C (fallback):** modo localhost con `.\scripts\dev.ps1`. Se documenta el límite en el README.

Para añadir Tauri a `desktop/` (requiere Rust y Build Tools ya instalados):

```powershell
cd desktop
npm install -D @tauri-apps/cli@latest
npx tauri init
npx tauri dev
```

Comprueba estos comandos contra <https://v2.tauri.app/start/create-project/> antes de ejecutarlos.

**Criterio de hecho:**

- [ ] Plan A o B: `npx tauri dev` abre la ventana de escritorio con la app funcionando. O plan C: `.\scripts\dev.ps1` levanta todo y el README explica el límite.
- [ ] Un clon limpio del repo arranca siguiendo solo el README.
- [ ] `.\scripts\test.ps1` en verde sobre el commit etiquetado.
- [ ] Checklist de entrega (sección 12) completo.

Horario de cierre:

| Hora | Qué |
|---|---|
| 14:15 | Congelación. Solo P3 hace merge a `main` a partir de aquí. |
| 14:15–14:30 | Commit final, tag, ensayo de la demo (los 9 pasos de `docs/07` más el benchmark) y respaldo. |
| 14:30–14:50 | Entrega en ByteArena. **No se deja para el último minuto.** |

## 11. Cortes de alcance si vamos tarde

Son los de `docs/08_BUILD_PLAN.md`, con el momento en que se decide cada uno. Decide P3 y se avisa en el chat.

| Señal | Corte |
|---|---|
| S1 sin cerrar a las 11:45 | Perfil seleccionado a mano; no hay inferencia automática de perfil. |
| S2 sin cerrar a las 12:35 | Solo SQLite + búsqueda textual (FTS5). Los embeddings quedan fuera. |
| Ollama no instalado o lento a las 12:35 | Un solo proveedor: el determinista, etiquetado como test. No se intentan tres proveedores a la vez. |
| Grafo sin terminar a las 13:15 | Grafo simple con datos reales de SQLite. Nada de 3D ni de animaciones. |
| Runner sin terminar a las 13:40 | Benchmark pequeño pero real, con *ground truth* claro. Menos casos, nunca cifras inventadas. |
| Tauri no compila a las 14:05 | Localhost como fallback, con el límite documentado en el README. |

Lo que **no** se recorta: política en el backend, filtros duros antes del ranking, consentimiento para datos sensibles, persistencia tras reiniciar y métricas calculadas por el código.

## 12. Checklist de entrega

Responsable: P3. Entre paréntesis, quién aporta cada punto.

- [ ] Repositorio público y URL correcta (P3).
- [ ] README con instalación, ejecución y configuración en Windows (P3).
- [ ] `.env.example` sin claves reales, y ningún `.env` en el repo (P3).
- [ ] Dataset sintético de demo incluido (`examples/`) (P3).
- [ ] Pruebas reproducibles y comando documentado: `.\scripts\test.ps1` (P1).
- [ ] Resultados calculados por el código, no escritos a mano: `benchmarks/results/` (P3).
- [ ] Capturas o vídeo de respaldo (P2).
- [ ] La app funciona sin internet en modo local/demo (P3 lo prueba con la red desconectada).
- [ ] La UI distingue con claridad los datos de demo de los reales (P2).
- [ ] Se puede demostrar la persistencia después de reiniciar (P1).
- [ ] Se puede demostrar una actualización y un archivo/olvido (P1).
- [ ] Se puede explicar el grafo y sus pesos (P2).
- [ ] Se ha probado una consulta libre nueva (los tres).
- [ ] `git status` limpio en `main`, tag creado y subido (P3).
- [ ] Entrega en ByteArena completada antes de las 14:50 (P3).

## 13. Dudas abiertas para el equipo

1. **Puerto 8765 ocupado** en el portátil de referencia por un `http.server` de otro proyecto. ¿Se cierra ese proceso o se cambia el puerto de MEMORA? Cambiarlo afecta a `.env.example`, a `scripts/_common.ps1` y al cliente del frontend.
2. **`.env.example` trae `MEMORA_PROVIDER=ollama`**, pero Ollama no está instalado y el plan fija el proveedor determinista por defecto. Conviene que el valor por defecto del ejemplo sea el determinista, con el nombre exacto que P1 y P3 acuerden.
3. **Ruta de la base de datos.** `dev.ps1` lanza el backend desde la raíz del repo y exporta `MEMORA_DATABASE_PATH` con la ruta absoluta de `data\memora.sqlite3` si no está definida. El `config.py` actual lee esa variable (`memora_database_path`); si P1 la renombra, hay que ajustar el script.
4. **Archivos sin versionar en `main`:** `.env.example`, `assets/`, `examples/`, `prompts/`, `WHATSAPP_MESSAGE.txt` y `Reto.pdf` aún no están en git. ¿Se versionan `Reto.pdf` y `WHATSAPP_MESSAGE.txt` en un repo que será público?
5. **Entorno de las otras dos máquinas.** La revisión de entorno solo cubre un portátil. Rust y Build Tools solo hacen falta en la máquina que empaquete (P3).
6. **`--reload` de uvicorn** no va activado por defecto en `dev.ps1`; se activa con `-Reload`.

---

## 14. Factor de innovación (qué se afirma y qué no)

Se adopta solo lo que es demostrable con el código real. No se construye nada nuevo de backend para esto durante la hackathon.

### Mensaje diferenciador (para el pitch y el README)
- **Política aplicada en código, no interpretada por un LLM.** Un perfil no puede guardar ni recuperar lo que su política prohíbe, aunque el modelo lo proponga.
- **Consentimiento explícito para datos sensibles**, con una lista base (`health`, `allergy`, `disability`, `financial_account`) que el perfil no puede desactivar.
- **Decisiones explicables:** qué regla permitió o denegó cada candidato, y por qué se recuperó cada recuerdo (puntuación desglosada).
- **Historial temporal en SQLite, sin base de datos de grafos:** versiones por recuerdo y eventos de auditoría sin contenido.
- **Extracción sin LLM como modo válido:** funciona sin conexión y con coste cero de tokens.

### Qué se hace en la hackathon
| Sprint | Quién | Añadido |
|---|---|---|
| S3 | P1 | `GET /graph` con relaciones reales y refuerzo por co-uso (ya previsto). Sin esto no se puede hablar de «grafo temporal». |
| S4 | P2 | En el panel del nodo: motivo de la decisión de política e historial de versiones (`GET /memories/{id}/versions`). En la ingesta: lista de candidatos con decisión y motivo. Los datos ya salen de la API. |
| S4 | P2 | Editor simple de la política del perfil (categorías permitidas, denegadas, sensibles y caducidad) sobre `PATCH /profiles/{id}`. Es el «reglas configurables» real. |
| S5 | P3 | Benchmark sin cambios: P@K, R@K, Irrelevant Rate, Update Accuracy, Persistence y latencia. |
| S6 | P3 | README y pitch con el mensaje diferenciador de arriba. |

### Qué NO se hace ni se afirma
- **Sin métrica de «ahorro de tokens» en el benchmark.** El extractor es determinista (0 tokens) y el extractor LLM no existe; cualquier cifra sería inventada.
- **Sin «memoria diferencial» por comparación de turnos.** MEMORA no guarda turnos de conversación (regla del reto).
- **Sin reglas tipo `user_explicitly_stated` / `after_turns` / `unless referenced_later`.** Necesitan un LLM que las interprete, lo que rompe «el LLM propone, el código decide».
- **Sin matriz de competencia con ❌ sin verificar.** Mem0 tiene instrucciones personalizadas, comparación con recuerdos existentes e historial; Zep tiene tipos de entidad propios y servicio gestionado. Cualquier comparación se verifica contra la documentación vigente antes de presentarla, y se formula como «configurado por prompt vs. aplicado en código».
- **Sin la frase «listo para activarse en la siguiente iteración».** El pitch afirma solo lo que la demo muestra.

### Después de la hackathon (orden sugerido)
1. Editor completo de políticas por perfil en la UI, con validación y vista previa del efecto sobre recuerdos existentes.
2. Línea temporal por recuerdo y colores por estado en el grafo (nuevo / modificado / sin cambios), sobre versiones y eventos.
3. Extractor LLM con un filtro previo por reglas que decide si vale la pena llamar al modelo. Aquí sí se mide el ahorro de tokens y de latencia frente a «llamar siempre», con el runner real.
4. Política retroactiva configurable (hoy la caducidad no se recalcula al cambiar `retention_days`).
