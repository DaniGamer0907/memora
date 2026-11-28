# Sprint 0 — backend: evidencia

## Instalación y arranque (PowerShell, desde la raíz del repo)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn memora.main:app --host 127.0.0.1 --port 8765
# alternativa equivalente (usa MEMORA_HOST/MEMORA_PORT): .\.venv\Scripts\python.exe -m memora
```

Versiones instaladas: fastapi 0.165.0, starlette 1.10.0, uvicorn 0.55.0, pydantic 2.14.4,
pydantic-settings 2.16.3, httpx 0.29.0, pytest 9.2.0 (Python 3.13.7).

## FTS5

Disponible en este Python (SQLite 3.50.4). `memories_fts` usa
`tokenize = 'unicode61 remove_diacritics 2'`; `medellin` encuentra `Medellín`.

## pytest

`15 passed, 1 warning in 0.68s` (0 fallados). El aviso es una deprecación de Starlette
(`httpx` en `TestClient`; sugiere `httpx2`), sin efecto funcional.

## Servidor real (`127.0.0.1:8765`, lanzado desde otro cwd)

`GET /health` → 200

```json
{"status":"ok","service":"memora-backend","version":"0.1.0","time":"2026-11-28T16:27:46.397Z",
 "database":{"ok":true,"path":"C:\\Users\\LENOVO\\Desktop\\memora\\memora\\data\\memora.sqlite3",
             "fts5":true,"schema_version":1,"profiles_count":4,"error":null},
 "provider":{"configured":"deterministic","is_test_provider":true,"chat_model":null,
             "embedding_model":null,"base_url":null,"has_api_key":false,"reachable":null}}
```

`GET /profiles` → 200, 4 perfiles: `travel_agent`, `shopping_agent`, `tutor_agent`, `health_context_demo`.

`GET /openapi.json` → 17 operaciones, 46 esquemas:

```
GET    /health                          (real)
GET    /profiles                        (real)
POST   /profiles                        501
PATCH  /profiles/{profile_id}           501
GET    /memories                        501
POST   /memories/ingest                 501
POST   /memories/retrieve               501
POST   /memories/{memory_id}/approve    501
PATCH  /memories/{memory_id}            501
DELETE /memories/{memory_id}            501
POST   /memories/{memory_id}/archive    501
GET    /memories/{memory_id}/versions   501
GET    /graph                           501
GET    /events                          501
GET    /providers                       501
POST   /providers/test                  501
POST   /benchmarks/run                  501
```

`POST /memories/retrieve` → 501 `{"detail":"No implementado todavía (previsto en Sprint 2)"}`.

Servidor detenido al terminar (PID 14000).

## Aviso: el puerto 8765 está compartido

Otro proceso ajeno a MEMORA escucha en `0.0.0.0:8765` (PID 17392:
`python -m http.server 8765 --directory ".../-AS_202620_PideUtb/sitio"`). No lo he tocado.
Uvicorn arranca igualmente en `127.0.0.1:8765` y Windows le da prioridad para esa IP, pero
mientras MEMORA no está arriba, `http://127.0.0.1:8765/health` responde un 404 HTML de ese
otro servidor, y `http://localhost:8765` puede resolverse por IPv6 hacia él. Conviene cerrar
ese proceso o cambiar `MEMORA_PORT`; el frontend debería usar `127.0.0.1`, no `localhost`.

## Desviaciones respecto a docs/06 y al plan

1. `status` incluye `pending` además de los 5 de docs/06: hace falta para
   `POST /memories/{id}/approve` ("candidato pendiente").
2. `memories_fts` es una tabla FTS5 independiente (`memory_id UNINDEXED, content`) sincronizada
   por triggers, no "external content": `memories` tiene PK de texto y sus rowid no son estables
   ante `VACUUM`.
3. La API expone `value`, `policy`, `memory_ids`, `details` ya decodificados en vez de las
   columnas `*_json`; `embedding_json` no se expone.
4. `MEMORA_PROVIDER` vale `deterministic` si no hay `.env` (plan); `.env.example` trae `ollama`.
   Valores esperados: `deterministic`, `ollama`, `openai_compat`.
5. `repositories/profiles.py` contiene dos funciones SQL (listar, insertar si falta) que usan
   `GET /profiles` y el seed; el resto de paquetes del árbol están vacíos.
6. Extras pequeños: `domain/ids.py` (`new_id`, `utcnow_iso`), `api/deps.py`, `__main__.py`,
   CORS también para el puerto 1420 (Tauri dev) y `tauri.localhost`.
7. Restricciones añadidas en SQL: CHECK de `scope`/`kind`/`status`, rangos [0,1] de
   `importance`/`confidence`/`weight`, índice único `(source, target, relation_type)` en
   relaciones, `ON DELETE CASCADE` en versiones y relaciones.
8. Campos no fijados por docs/06 y definidos aquí (revisables por P1): parámetros de consulta de
   `GET /memories`, `/graph`, `/events`; cuerpos de `approve`, `archive`, `providers/test`,
   `benchmarks/run`; valores de `sensitivity`, `consent_status` y `policy_decision`.
9. Arrancar el servidor creó `data/memora.sqlite3` (fuera de `backend/`, ignorado por git): es la
   ruta configurada en `MEMORA_DATABASE_PATH`.
