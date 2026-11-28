# 02 — Product specification

## Plataformas y forma del producto

Aplicación de escritorio para Windows como objetivo inicial. La interfaz puede ejecutarse en modo desarrollo como una web local y empaquetarse en Tauri 2 cuando el flujo principal esté estable.

## Navegación principal

1. **Overview:** resumen de perfiles, recuerdos activos, recuerdos archivados, eventos recientes y estado de proveedor.
2. **Memory Graph:** grafo interactivo de recuerdos y relaciones.
3. **Agent Profiles:** crear, editar, duplicar y seleccionar perfiles.
4. **Memory Explorer:** buscar, filtrar, consultar, editar, archivar y eliminar recuerdos.
5. **Models:** configurar proveedores, modelos y roles (LLM, embeddings).
6. **Benchmarks:** ejecutar pruebas y comparar memoria genérica, por perfil y por perfil+grafo.
7. **Settings:** privacidad, almacenamiento, exportación/importación y logs.

## Referencia visual

Ver `../assets/memora-ui-reference.png`.

Interpretación de la referencia:
- tema oscuro, visual moderno y legible;
- barra lateral fija;
- encabezado con búsqueda global y estado de proveedor;
- indicadores compactos arriba;
- grafo en zona central;
- panel lateral con detalle del recuerdo seleccionado y sus relaciones;
- actividad reciente en zona inferior;
- tamaño de nodo = importancia estimada;
- grosor de arista = fuerza de relación.

La imagen es una guía visual, no un requisito de copiar cada texto o cifra. No mostrar métricas ficticias como si fueran reales.

## Historias de usuario esenciales

### Perfil

- Como usuario, quiero crear un perfil “Travel Agent” con una política de memoria específica.
- Como usuario, quiero elegir explícitamente el perfil que recibe una consulta durante la demo.
- Como usuario, quiero ver qué reglas hicieron que un dato fuera guardado, ignorado o marcado para confirmación.

### Recuerdos

- Como usuario, quiero ingresar un mensaje y ver qué recuerdos candidatos extrae el sistema.
- Como usuario, quiero ver y aprobar candidatos antes de guardarlos, al menos para datos sensibles o ambiguos.
- Como usuario, quiero que un dato cambiante reemplace su valor actual y conserve historial.
- Como usuario, quiero recuperar recuerdos relevantes con una explicación breve.
- Como usuario, quiero archivar o eliminar un recuerdo y comprobar que deja de aparecer en nuevas recuperaciones.

### Grafo

- Como usuario, quiero seleccionar un nodo y ver sus atributos y relaciones.
- Como usuario, quiero que el tamaño de los nodos refleje importancia y el grosor de las aristas su fuerza.
- Como usuario, quiero filtrar el grafo por perfil, categoría y estado.

### Modelos

- Como usuario, quiero conectar Ollama local.
- Como usuario, quiero configurar una API compatible con OpenAI.
- Como usuario, quiero seleccionar modelos por función: extracción/razonamiento, embeddings y respuesta.
- Como usuario, quiero saber si una operación se procesó localmente o se envió a un proveedor remoto.

## MVP obligatorio (P0)

1. Aplicación ejecutable en modo local.
2. Tres perfiles de ejemplo.
3. Ingreso de información y extracción o creación de recuerdos.
4. Persistencia SQLite.
5. Filtro obligatorio por perfil y política antes de recuperar.
6. Actualización de un hecho cambiante con historial.
7. Recuperación selectiva con razones.
8. Archivo/olvido explícito.
9. Grafo visible con nodos y aristas.
10. Proveedor local Ollama o proveedor simulado determinista para ejecutar pruebas sin internet.
11. Pruebas reproducibles y resultados calculados realmente.

## Deseable (P1)

- LM Studio.
- API remota compatible con OpenAI.
- Embeddings semánticos reales y búsqueda híbrida.
- Reglas de expiración automática.
- Importar/exportar recuerdos JSON.
- Benchmark con comparación de tres modos.

## No sacrificar

- No sacrificar funcionamiento por animaciones.
- No presentar datos de ejemplo como datos reales.
- No permitir que la búsqueda vectorial salte filtros de privacidad o perfil.
- No depender de una API externa para la demo básica.
- No hacer que el LLM tenga autoridad exclusiva para decidir acceso, borrar o actualizar datos.
