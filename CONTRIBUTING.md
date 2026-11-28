# Guia de contribucion

## Quien toca que
| Persona | Carpetas |
|---|---|
| P1 Backend / memoria | `backend/src/memora/**`, `backend/tests/` |
| P2 Frontend / grafo | `desktop/src/**` |
| P3 Integracion / evaluacion / entrega | `backend/src/memora/providers/`, `backend/src/memora/benchmark/`, `scripts/`, `desktop/src-tauri/`, `benchmarks/`, `README.md` |

## Reglas
- Una rama por persona (`p1/...`, `p2/...`, `p3/...`); merge a `main` por PR al cerrar cada sprint.
- Solo P1 cambia el contrato API (modelos Pydantic / `/openapi.json`), avisando al equipo.
- P3 congela el codigo a las 14:15.
- No subir `.env`, `data/*.sqlite3`, `node_modules`, `.venv` ni `benchmarks/results` escritos a mano.
