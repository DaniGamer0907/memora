# MEMORA Desktop — paquete de contexto y construcción

> **Estado:** propuesta y especificación inicial para desarrollar durante la hackathon.  
> **Nombre provisional:** MEMORA (verificar disponibilidad del nombre antes de publicar como producto comercial).  
> **Objetivo del paquete:** permitir que Claude u otro modelo de programación entienda el concepto, las decisiones, el alcance y la demo esperada sin necesitar esta conversación.

## Empieza aquí

1. Lee `docs/01_PROJECT_BRIEF.md` para entender el problema y la propuesta.
2. Revisa `assets/memora-ui-reference.png` para captar la dirección visual deseada.
3. Lee `docs/02_PRODUCT_SPEC.md`, `docs/03_ARCHITECTURE.md` y `docs/04_MEMORY_ENGINE.md`.
4. Revisa `examples/` para los perfiles y el conjunto de datos de la demostración.
5. Copia el contenido de `prompts/CLAUDE_MASTER_PROMPT.md` en Claude junto con este ZIP, o pídele que lea el archivo directamente.

## Qué es MEMORA

MEMORA es una aplicación de escritorio para gestionar memoria adaptativa de agentes de IA. Combina dos ideas:

1. **Memoria adaptada al perfil:** cada agente (viajes, compras, tutor, etc.) tiene políticas propias sobre qué puede guardar, cuánto tiempo conservarlo, cómo actualizarlo, qué puede recuperar y qué debe olvidar.
2. **Grafo dinámico de recuerdos:** los recuerdos son nodos y sus relaciones son conexiones ponderadas. El tamaño del nodo representa importancia/utilidad estimada; el grosor de la conexión representa fuerza de relación. Las conexiones pueden reforzarse cuando dos recuerdos se usan juntos de forma pertinente y debilitarse con el tiempo.

**Propuesta de valor:** no existe una única política de memoria adecuada para todos los agentes. MEMORA adapta qué recordar y cómo usarlo según la tarea y el perfil, conservando trazabilidad.

## Qué incluye este ZIP

- `assets/memora-ui-reference.png`: referencia visual de la interfaz solicitada.
- `docs/`: brief, alcance, arquitectura, lógica del motor, privacidad, pruebas, demo y plan de trabajo.
- `examples/agent_profiles.json`: ejemplos iniciales de políticas por perfil.
- `examples/demo_dataset.json`: recuerdos y consultas sintéticas para probar la demo.
- `prompts/CLAUDE_MASTER_PROMPT.md`: instrucciones para que Claude diseñe e implemente el producto.
- `WHATSAPP_MESSAGE.txt`: resumen para compartir con el equipo.

## Qué NO es este ZIP

- No contiene una aplicación ya implementada.
- La imagen es una **maqueta conceptual** generada para orientar el diseño; los textos y cifras que aparecen dentro de ella son ilustrativos, no resultados reales.
- Las métricas del producto deberán calcularse ejecutando las pruebas. No se deben inventar resultados.
- Las tecnologías indicadas son una propuesta inicial; se permite ajustar detalles si se mantiene el objetivo, la trazabilidad y la posibilidad de demostrar el sistema.

## Prioridad de desarrollo

Construir primero un flujo vertical que funcione de extremo a extremo:

**crear perfil → ingresar información → aplicar política → guardar/actualizar → recuperar por consulta → mostrar por qué se recuperó → persistir tras reiniciar.**

Después añadir el grafo, el olvido automático y la integración de más proveedores. Si el tiempo es limitado, una app web local dentro de Tauri durante la fase final es mejor que una app de escritorio visualmente completa sin motor funcional.

## Restricciones conocidas del entorno de desarrollo

El equipo principal de desarrollo ha usado Windows 11, Python, FastAPI, React/Next.js, Ollama y Docker. El portátil de referencia tiene Ryzen 7 7730U, 16 GB de RAM y GPU integrada; por tanto, no asumir CUDA ni GPU dedicada. Para la demo local, comenzar con un modelo pequeño ya instalado o fácilmente disponible y permitir un proveedor simulado determinista para pruebas.

## Referencias técnicas oficiales

- Tauri: https://tauri.app/ y https://v2.tauri.app/
- Ollama API: https://github.com/ollama/ollama/blob/main/docs/api.md
- Ollama OpenAI compatibility: https://github.com/ollama/ollama/blob/main/docs/openai.md
- LM Studio API: https://lmstudio.ai/docs/developer/rest
- LM Studio local server: https://lmstudio.ai/docs/developer/core/server
- LiteLLM (opcional): https://docs.litellm.ai/
- React Flow: https://reactflow.dev/
- SQLite: https://www.sqlite.org/docs.html

Antes de implementar, Claude debe revisar la documentación vigente de las versiones elegidas y no asumir que un endpoint o método sigue igual.
