# 03 — Arquitectura propuesta

## Decisión de alto nivel

**Desktop shell:** Tauri 2 + React + TypeScript.  
**Backend de dominio:** Python + FastAPI.  
**Persistencia inicial:** SQLite.  
**Visualización del grafo:** React Flow (o Cytoscape.js si el equipo lo prefiere).  
**Proveedores:** adaptadores separados para Ollama, LM Studio y APIs compatibles.

La arquitectura debe mantener el motor de memoria independiente de la interfaz y del proveedor LLM.

## Diagrama

```mermaid
flowchart TD
  UI[MEMORA Desktop: Tauri + React] --> API[FastAPI: Memory Engine]
  API --> POLICY[Profile & Policy Engine]
  API --> RET[Hybrid Retrieval]
  API --> LIFE[Memory Lifecycle]
  POLICY --> DB[(SQLite)]
  RET --> DB
  LIFE --> DB
  API --> GW[Model Gateway]
  GW --> O[Ollama local]
  GW --> LM[LM Studio local]
  GW --> REM[Remote API / OpenAI-compatible]
  API --> AUD[Audit Events]
  AUD --> DB
```

## Responsabilidades

### Desktop

- Navegación, formularios y visualizaciones.
- Configuración de proveedor/modelo.
- Mostrar trazas de extracción, política y recuperación.
- No implementar lógica de privacidad únicamente en el frontend.

### FastAPI / Memory Engine

- Validar los datos recibidos.
- Aplicar filtros de perfil y sensibilidad.
- Orquestar extracción, almacenamiento, actualización y recuperación.
- Registrar eventos auditables.
- Devolver recuerdos acompañados de razones/score components.

### SQLite

Fuente de verdad para perfiles, recuerdos, versiones, relaciones y eventos. No guardar solo embeddings: el contenido y el estado del recuerdo deben ser consultables y exportables.

### Model Gateway

Interfaz común para completar prompts y generar embeddings. El resto del motor no debe conocer detalles específicos del proveedor.

## Estrategia de proveedores

### 1. Ollama — primera integración

- Servidor local habitual: `http://localhost:11434`.
- Utilizar la API oficial o endpoints compatibles según la necesidad.
- Consultar modelos disponibles al conectar, si la versión instalada lo permite.
- Para la primera demo, usar un modelo pequeño disponible en el equipo. El usuario ha trabajado previamente con `qwen3:4b`, `qwen3:8b` y `qwen2.5-coder:7b`; comprobar qué modelos están instalados, no asumirlo.
- Embeddings pueden proceder de un modelo dedicado; no utilizar el modelo generativo como embedding si el proveedor no soporta embeddings.

### 2. LM Studio — segundo proveedor local (deseable)

- Servidor local habitual: `http://localhost:1234`.
- Ofrece API REST y endpoints compatibles con OpenAI, entre otros.
- Implementar después de estabilizar Ollama.

### 3. API externa

- Añadir un adaptador compatible con OpenAI para endpoints remotos.
- API keys solo en backend/almacenamiento seguro del sistema operativo; nunca exponer claves al bundle frontend ni registrarlas en logs.
- Avisar al usuario cuando el contenido vaya a salir del equipo.

### Abstracción sugerida

```python
class LLMProvider:
    async def chat(self, messages, *, model, temperature=0.0, json_schema=None): ...

class EmbeddingProvider:
    async def embed(self, texts, *, model): ...

class ModelGateway:
    def get_llm(self, provider_config) -> LLMProvider: ...
    def get_embeddings(self, provider_config) -> EmbeddingProvider: ...
```

Es pseudocódigo contractual, no implementación completa. Usar modelos Pydantic para validar las entradas y salidas estructuradas.

## Almacenamiento y búsqueda

Para el MVP:
- SQLite como almacenamiento transaccional.
- SQLite FTS5 o búsqueda textual como fallback robusto.
- Embeddings opcionales y desacoplados.
- Índice vectorial local solo si se puede probar sin complicar el empaquetado.
- Todas las estrategias de retrieval deben aplicar primero los filtros duros de perfil, estado, vigencia y sensibilidad.

No se necesita Supabase ni servidor remoto para la primera demo. Considerar PostgreSQL/pgvector solo si realmente se necesita multiusuario o sincronización posterior.

## Empaquetado

Durante desarrollo, correr frontend y backend por separado. En fase final, Tauri debe abrir la interfaz y gestionar el backend local (sidecar o proceso hijo) con inicio/cierre controlado, health check y puerto local no expuesto a la red. Si el empaquetado consume demasiado tiempo, entregar la demo por localhost y dejar Tauri como shell probado o como siguiente iteración; no ocultar esa limitación.

## Manejo de errores

- Proveedor local apagado: informar claramente y habilitar modo de pruebas determinista.
- API externa sin key: no romper la aplicación; permitir modo local.
- Modelo no disponible: permitir seleccionar otro.
- Embeddings fallidos: fallback a búsqueda textual y registrar la degradación.
- Backend inaccesible: mostrar health state y opción de reconectar.
