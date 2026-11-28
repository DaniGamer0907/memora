# 01 — Project brief

## Nombre

**MEMORA Desktop** (nombre provisional)

**Tagline:** *Adaptive memory for AI agents.*  
**Frase de presentación:** «No es una memoria mejor para todos; es la memoria correcta para cada tarea».

## Problema

Muchos sistemas de memoria para agentes tratan la información de manera genérica: almacenan hechos y conversaciones con políticas similares, aunque distintos agentes tengan objetivos, permisos y horizontes temporales diferentes.

Un agente de viajes, uno de compras y un tutor no deberían recuperar exactamente la misma información ni conservar todos los datos durante el mismo periodo. Una memoria genérica puede introducir contexto irrelevante, gastar tokens, mezclar información de ámbitos distintos y mantener recuerdos que ya no son válidos.

Además, la información no vive aislada: algunos recuerdos se relacionan y se utilizan juntos. Una memoria útil debería representar esas relaciones y permitir inspeccionar cómo se formaron.

## Solución

MEMORA es una aplicación de escritorio y un motor de memoria reutilizable que permite:

1. Crear perfiles de agentes con políticas específicas.
2. Extraer candidatos a recuerdo desde mensajes o datos de entrada.
3. Filtrar qué se guarda según la política, los permisos y la sensibilidad.
4. Actualizar recuerdos cuando cambian los hechos, manteniendo historial.
5. Recuperar únicamente recuerdos permitidos y pertinentes para la consulta.
6. Representar recuerdos y relaciones en un grafo dinámico.
7. Aplicar expiración, archivo u olvido explícito con trazabilidad.
8. Conectar modelos locales o remotos sin acoplar el motor a un único proveedor.

## Dos innovaciones que se combinan

### A. Profile-Aware Memory

Cada agente tiene un perfil que decide:

- qué tipos de información puede guardar;
- qué datos debe ignorar o pedir confirmar;
- qué duración o regla de expiración se aplica;
- qué ámbito puede consultar;
- qué datos son sensibles y requieren consentimiento;
- cómo se actualizan los hechos cambiantes;
- cuántos recuerdos y qué tipos puede recuperar.

### B. Dynamic Memory Graph

- Los recuerdos son nodos.
- Las relaciones semánticas, temporales, causales o de uso conjunto son aristas.
- El tamaño del nodo representa importancia/utilidad estimada, no solo frecuencia.
- El grosor de la arista representa fuerza de relación.
- Una relación se refuerza cuando recuerdos relacionados se usan juntos de forma pertinente, no simplemente porque aparezcan en la misma conversación.
- Las relaciones pueden debilitarse o expirar según políticas de mantenimiento.

El grafo es una representación inspeccionable y una señal auxiliar de recuperación. No se debe presentar como una red neuronal ni como un GNN si no se implementa realmente.

## Usuarios y casos de uso

- Desarrolladores que construyen agentes especializados.
- Equipos que quieren inspeccionar y depurar qué recuerda un agente.
- Proyectos que necesitan memoria persistente con control local de datos.

## Diferenciador

MEMORA no propone solo “guardar conversaciones en una base vectorial”. Su enfoque es combinar políticas por perfil, ciclo de vida de recuerdos, relaciones dinámicas y explicabilidad: cada recuperación debe poder mostrar **qué recuerdo se usó, por qué, para qué perfil y bajo qué política**.

## Alcance para la hackathon

El objetivo realista es demostrar un prototipo verificable, no construir un producto comercial completo. Debe funcionar un escenario end-to-end con al menos tres perfiles, persistencia, recuperación selectiva, actualización de un dato, olvido/archivo y comparación contra una memoria genérica.

## Fuera de alcance inicial

- Entrenar un modelo fundacional propio.
- Sincronización cloud multiusuario.
- Automatización médica o decisiones clínicas.
- Integraciones con todos los frameworks de agentes.
- Aprendizaje automático complejo del peso de cada relación.
- Sistema multi-tenant de producción.
