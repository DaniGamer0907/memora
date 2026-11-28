# 07 — Demo y evaluación verificable

## Objetivo de la demo

Demostrar que usar perfiles especializados reduce recuerdos irrelevantes y mejora la recuperación contextual frente a una memoria genérica, sin perder persistencia ni capacidad de actualización.

## Modos comparados

1. **Generic baseline:** una sola memoria compartida, sin políticas por perfil.
2. **Profile-aware:** los filtros y las reglas de retención dependen del perfil, sin propagación por grafo.
3. **MEMORA full:** perfil + recuperación híbrida + relaciones ponderadas + trazabilidad.

Los tres modos deben utilizar el mismo dataset y el mismo conjunto de consultas. No favorecer artificialmente al sistema propuesto.

## Escenario sintético

Usar un usuario ficticio `DemoUser` y esta entrada:

«Me mudé a Medellín, tengo un presupuesto de 2 millones COP, estudio Ingeniería de Sistemas y tengo alergia a la penicilina».

La alergia es un dato sensible ficticio: solo se almacena en el perfil expresamente autorizado después de consentimiento. Los otros perfiles no pueden acceder a ella.

Consultas de ejemplo:

- Travel Agent: «Organiza un viaje con mi presupuesto».
- Shopping Agent: «Sugiere un portátil dentro de mi presupuesto».
- Tutor Agent: «¿Qué carrera estudio y cómo debería organizar mi aprendizaje?».
- Health-context demo: «¿Qué alergia indicó DemoUser?» (solo con consentimiento y en perfil autorizado; no ofrecer consejo médico).

## Secuencia funcional en vivo

1. Crear/seleccionar perfil Travel Agent.
2. Ingresar el mensaje sintético.
3. Mostrar candidatos, política aplicada y recuerdos guardados.
4. Cambiar a Shopping Agent y comprobar qué recuerdos puede ver.
5. Cambiar a Tutor y recuperar carrera/preferencias académicas.
6. Cambiar un atributo versionable (p. ej., presupuesto o semestre) y mostrar valor vigente + historial.
7. Archivar un recuerdo temporal y demostrar que ya no aparece en recuperación normal.
8. Cerrar y reiniciar la app/backend; repetir una consulta para demostrar persistencia.
9. Abrir Memory Graph y mostrar nodos, relaciones, peso y explicación.
10. Ejecutar el benchmark.

## Métricas

### Precision@K

`precision@k = relevant_retrieved / k`

Si se devuelven menos de k resultados, documentar si el denominador utilizado es k o número devuelto y mantener la misma definición en todos los modos.

### Recall@K

`recall@k = relevant_retrieved / total_relevant_in_ground_truth`

### Irrelevant Memory Rate

`irrelevant_rate = irrelevant_retrieved / total_retrieved`

### Update Accuracy

Porcentaje de escenarios de actualización donde el valor actual correcto queda activo y el anterior se conserva como versión/historial, no como valor actual duplicado.

### Persistence Success

Porcentaje de recuerdos aceptados que siguen disponibles después de cerrar/reabrir el proceso, respetando sus permisos.

### Retrieval latency

Tiempo desde request hasta respuesta de recuperación. Reportar mediana y p95 si hay suficientes ejecuciones; indicar hardware, modelo, proveedor y dataset.

### Context size / tokens

Tokens enviados al LLM por consulta, solo si el tokenizador/proveedor permite medirlos de forma fiable. Si es aproximado, etiquetarlo como aproximación.

## Reproducibilidad

- Mantener dataset y ground truth versionados.
- Ejecutar el mismo conjunto de casos en cada modo.
- Separar la evaluación determinista del comportamiento LLM.
- Registrar versión, proveedor, modelo, temperatura, hardware, fecha y comando.
- No incluir métricas en README o demo hasta haberlas medido.
- Incluir casos donde la memoria relevante no se encuentra para evitar un benchmark trivial.

## Validación independiente

La app debe permitir a un juez ingresar una consulta libre, elegir un perfil y observar los recuerdos recuperados y bloqueados. Mostrar explicación de decisión. No usar respuestas hardcodeadas. El proveedor simulado puede usarse en tests automatizados, pero la demo principal debe mostrar al menos una ejecución con el motor real de memoria.
