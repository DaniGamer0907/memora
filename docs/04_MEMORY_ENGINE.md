# 04 — Especificación del Memory Engine

## Principio central

El LLM puede proponer recuerdos y relaciones, pero el código aplica las políticas. No confiar al LLM decisiones finales sobre permisos, ámbitos, expiración, acceso a datos sensibles o eliminación.

## Ciclo de vida

```mermaid
flowchart TD
  A[Mensaje / evento] --> B[Elegir perfil y propósito]
  B --> C[Extraer candidatos]
  C --> D[Validar esquema y normalizar]
  D --> E[Aplicar política y sensibilidad]
  E --> F{¿Permitido?}
  F -->|No| G[Ignorar o solicitar confirmación]
  F -->|Sí| H{¿Nuevo, duplicado o conflicto?}
  H -->|Nuevo| I[Crear recuerdo]
  H -->|Duplicado| J[Reforzar evidencia / actualizar metadatos]
  H -->|Conflicto| K[Actualizar valor actual + versionar]
  I --> L[Crear/actualizar relaciones]
  J --> L
  K --> L
  L --> M[Persistir y registrar evento]
  N[Consulta] --> O[Filtrar por perfil, permisos y vigencia]
  O --> P[Buscar y puntuar candidatos]
  P --> Q[Recuperar top-k con explicación]
  R[Mantenimiento] --> S[Expirar, archivar o eliminar]
```

## Tipos de memoria iniciales

- **Semántica:** hechos relativamente estables (vive en una ciudad, estudia un programa).
- **Episódica:** eventos o experiencias con fecha (se mudó, realizó un viaje).
- **Procedimental:** preferencias o instrucciones de cómo realizar una tarea (prefiere respuestas con ejemplos).

No es obligatorio implementar tres subsistemas separados. Pueden ser etiquetas en un mismo modelo de datos.

## Estructura conceptual de un recuerdo

```json
{
  "id": "mem_...",
  "profile_id": "travel_agent",
  "scope": "profile",
  "kind": "semantic",
  "category": "travel_budget",
  "subject": "user",
  "predicate": "travel_budget",
  "value": "2000000 COP",
  "content": "El presupuesto de viaje indicado es 2.000.000 COP.",
  "importance": 0.82,
  "confidence": 0.96,
  "sensitivity": "normal",
  "consent_status": "not_required",
  "source": "user_message",
  "status": "active",
  "created_at": "ISO-8601",
  "updated_at": "ISO-8601",
  "last_accessed_at": null,
  "expires_at": null,
  "access_count": 0,
  "embedding_ref": null
}
```

Este es un ejemplo de forma; definir enums y validación real en código. Guardar fechas UTC internamente y convertir a local en la UI.

## Reglas de almacenamiento

1. Extraer candidatos estructurados con un LLM o parser.
2. Normalizar sujeto, atributo, valor y vigencia.
3. Validar que el perfil permite la categoría.
4. Aplicar lista de exclusión y sensibilidad.
5. Si es sensible (por ejemplo, información de salud), no guardar automáticamente: requerir consentimiento explícito y restringir el ámbito.
6. Detectar duplicados por clave canónica y similitud; evitar duplicar el mismo hecho.
7. Registrar fuente y confianza.
8. Permitir confirmación del usuario para hechos ambiguos o de alto impacto.

## Actualización y contradicciones

Usar una clave canónica para hechos actualizables, por ejemplo:

- `user.current_city`
- `user.current_semester`
- `user.travel_budget`

Si llega un valor nuevo para una clave activa:

- no mantener dos valores incompatibles como si ambos fueran actuales;
- guardar el valor anterior en `memory_versions` con fecha de supersesión;
- actualizar el valor vigente;
- guardar la fuente y el motivo del cambio;
- pedir confirmación si el conflicto no puede resolverse de forma segura.

Los hechos episódicos no siempre deben reemplazarse: un historial de ciudades anteriores puede ser válido como evento, aunque solo exista una ciudad actual.

## Recuperación selectiva

Orden sugerido:

1. Seleccionar perfil o contexto de tarea. En el MVP, el usuario selecciona el perfil manualmente para que la validación sea reproducible.
2. Aplicar filtros duros: profile scope, allowlist, consentimiento, `status=active`, vigencia y permisos.
3. Generar candidatos textuales y, si está habilitado, semánticos.
4. Calcular score y explicar sus componentes.
5. Añadir recuerdos relacionados solo si también pasan los filtros duros.
6. Devolver top-k y un pequeño contexto para el agente.
7. Registrar qué recuerdos fueron usados y por qué.

### Score heurístico inicial

Puede comenzar con:

`score = 0.35 * semantic_similarity + 0.20 * profile_relevance + 0.15 * importance + 0.10 * confidence + 0.10 * recency + 0.10 * graph_activation`

- Cada componente se normaliza a `[0, 1]`.
- Los pesos son configurables y solo una hipótesis inicial; deben ajustarse con benchmark.
- Perfil, consentimiento, estado y vigencia son filtros obligatorios, no factores que se puedan compensar con un score alto.
- Si no existe embedding, redistribuir/omitir la parte semántica y usar búsqueda textual; indicar el modo utilizado.
- La recencia debe depender de la categoría: un dato estable no debería perder relevancia solo por ser antiguo.
- La frecuencia de uso puede influir con saturación logarítmica y peso bajo, nunca dominar la importancia.

## Grafo dinámico

### Nodo

- memoria;
- color: tipo o perfil;
- tamaño: importancia estimada, opcionalmente utilidad/feedback;
- estado visual: activo, archivado, expirado.

Propuesta de escala visual:

`node_size = min_size + (max_size - min_size) * importance`

No usar `access_count` como único factor. Un recuerdo crítico mencionado una sola vez puede ser importante.

### Arista

- `source_memory_id`, `target_memory_id`;
- `relation_type` (related_to, supports, supersedes, co_used_with, temporal_before, etc.);
- `weight` entre 0 y 1;
- `created_at`, `last_reinforced_at`.

Grosor visual derivado de `weight`.

### Refuerzo

Reforzar una arista cuando ambos recuerdos fueron usados conjuntamente en una recuperación pertinente o el usuario confirma que la relación fue útil. No reforzar indiscriminadamente cada vez que dos recuerdos aparecen en un prompt.

Una regla simple inicial:

`new_weight = min(1.0, old_weight + learning_rate * (1 - old_weight))`

Aplicar decaimiento temporal opcional para relaciones no utilizadas:

`decayed_weight = old_weight * exp(-lambda * elapsed_days)`

Los parámetros deben ser configurables y evaluados; no afirmar que esta fórmula es óptima.

## Olvido y retención

Separar:

- **Expirar:** el recuerdo deja de ser vigente por una regla temporal.
- **Archivar:** se excluye de la recuperación normal, pero se conserva por historial.
- **Eliminar:** borrado definitivo, según la política y controles del usuario.
- **Superseder:** el recuerdo fue reemplazado por uno más actual; conservar historial versionado cuando proceda.

No olvidar solo por baja frecuencia. Combinar TTL, utilidad, vigencia, perfil, confirmación y controles explícitos. Permitir inspeccionar la razón de archivo o expiración.
