# 06 — Modelo de datos y contrato API sugerido

## Tablas mínimas SQLite

### `agent_profiles`

- `id TEXT PRIMARY KEY`
- `name TEXT NOT NULL`
- `description TEXT`
- `policy_json TEXT NOT NULL`
- `created_at TEXT NOT NULL`
- `updated_at TEXT NOT NULL`

### `memories`

- `id TEXT PRIMARY KEY`
- `profile_id TEXT NOT NULL`
- `scope TEXT NOT NULL` — profile/shared
- `kind TEXT NOT NULL` — semantic/episodic/procedural
- `category TEXT NOT NULL`
- `canonical_key TEXT`
- `subject TEXT`
- `predicate TEXT`
- `value_json TEXT`
- `content TEXT NOT NULL`
- `importance REAL NOT NULL`
- `confidence REAL NOT NULL`
- `sensitivity TEXT NOT NULL`
- `consent_status TEXT NOT NULL`
- `source TEXT NOT NULL`
- `status TEXT NOT NULL` — active/archived/expired/superseded/deleted
- `created_at TEXT NOT NULL`
- `updated_at TEXT NOT NULL`
- `last_accessed_at TEXT`
- `expires_at TEXT`
- `access_count INTEGER NOT NULL DEFAULT 0`
- `embedding_json TEXT` (solo fallback/prototipo; preferir almacenamiento/index vectorial adecuado si se escala)

### `memory_versions`

- `id TEXT PRIMARY KEY`
- `memory_id TEXT NOT NULL`
- `previous_value_json TEXT`
- `new_value_json TEXT`
- `change_reason TEXT`
- `source TEXT`
- `created_at TEXT NOT NULL`

### `memory_relations`

- `id TEXT PRIMARY KEY`
- `source_memory_id TEXT NOT NULL`
- `target_memory_id TEXT NOT NULL`
- `relation_type TEXT NOT NULL`
- `weight REAL NOT NULL`
- `created_at TEXT NOT NULL`
- `last_reinforced_at TEXT`

### `memory_events`

- `id TEXT PRIMARY KEY`
- `profile_id TEXT`
- `event_type TEXT NOT NULL`
- `memory_ids_json TEXT`
- `details_json TEXT`
- `created_at TEXT NOT NULL`

Añadir índices por `profile_id`, `canonical_key`, `status`, `expires_at`, categorías y relaciones. Usar claves foráneas. Guardar timestamps ISO-8601 en UTC.

## Endpoints FastAPI mínimos

| Método | Ruta | Propósito |
|---|---|---|
| GET | `/health` | Estado del backend y proveedores |
| GET | `/profiles` | Listar perfiles |
| POST | `/profiles` | Crear perfil |
| PATCH | `/profiles/{id}` | Actualizar política |
| GET | `/memories` | Buscar/listar con filtros |
| POST | `/memories/ingest` | Extraer y proponer recuerdos desde texto |
| POST | `/memories/{id}/approve` | Aprobar candidato pendiente |
| POST | `/memories/retrieve` | Recuperar recuerdos por perfil y consulta |
| PATCH | `/memories/{id}` | Editar recuerdo |
| POST | `/memories/{id}/archive` | Archivar recuerdo |
| DELETE | `/memories/{id}` | Eliminar recuerdo |
| GET | `/memories/{id}/versions` | Historial de cambios |
| GET | `/graph` | Nodos/aristas filtrados por perfil |
| GET | `/events` | Actividad/auditoría |
| GET | `/providers` | Estado y configuración no secreta |
| POST | `/providers/test` | Probar conexión a proveedor |
| POST | `/benchmarks/run` | Ejecutar benchmark reproducible |

## Esquema de ingestión

Entrada:

```json
{
  "profile_id": "travel_agent",
  "text": "Me mudaré a Medellín y mi presupuesto de viaje es 2 millones COP.",
  "source": "user_message",
  "require_approval": false
}
```

Respuesta esperada (ejemplo):

```json
{
  "candidates": [
    {
      "canonical_key": "user.destination_city",
      "content": "El destino indicado es Medellín.",
      "category": "destination",
      "importance": 0.7,
      "confidence": 0.9,
      "policy_decision": "allow",
      "reason": "La categoría destination está permitida por travel_agent"
    }
  ],
  "stored_ids": [],
  "requires_confirmation": []
}
```

No exigir que el LLM produzca IDs. Los IDs se generan en backend.

## Esquema de recuperación

Entrada:

```json
{
  "profile_id": "travel_agent",
  "query": "Organiza un viaje con el presupuesto disponible",
  "top_k": 5
}
```

Respuesta debe incluir:

- `memories`: recuerdos recuperados;
- `score`: score total;
- `score_components`: desglose;
- `reason`: explicación legible;
- `retrieval_mode`: hybrid/semantic/lexical;
- `blocked_count` o explicación de exclusiones sin revelar contenidos privados;
- `context_text`: contexto breve para el agente, si aplica.

No enviar al frontend contenido de recuerdos bloqueados.
