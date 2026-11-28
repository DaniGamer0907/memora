# 08 — Plan de construcción para la hackathon

## Regla de oro

Primero un flujo end-to-end verificable. Después visualización avanzada y empaquetado. No empezar por animaciones, login, nube ni diseño detallista.

## Plan para la ventana 10:40 a. m. – 2:30 p. m.

| Hora | Resultado esperado |
|---|---|
| 10:40–10:55 | Crear repositorio, scaffold, arquitectura final y esquema SQLite |
| 10:55–11:25 | CRUD de perfiles/recuerdos y persistencia |
| 11:25–11:55 | Ingestión, políticas de perfil y proveedor Ollama o stub determinista |
| 11:55–12:25 | Retrieval por perfil, explicación de resultados y filtros de privacidad |
| 12:25–12:50 | Actualización/versionado, archivo y eventos de auditoría |
| 12:50–1:25 | UI esencial y grafo de nodos/aristas |
| 1:25–1:55 | Dataset, benchmark, pruebas y corrección de fallos |
| 1:55–2:15 | Integración, README, instalación y empaquetado/fallback local |
| 2:15–2:30 | Congelar código, commit/tag, ensayo de demo y respaldo |

Ajustar el horario si las reglas del evento cambian. La hora oficial de entrega de ByteArena debe respetarse; entregar antes del cierre, no al iniciar el demo.

## División de trabajo posible

Si el equipo tiene tres personas:

- **Backend / memoria:** SQLite, perfiles, políticas, ingestión, retrieval, updates y tests.
- **Frontend / visualización:** Tauri/React, pantallas, grafo, estados y API client.
- **Integración / evaluación / pitch:** dataset, benchmark, pruebas, documentación, demo, GitHub y ByteArena.

Con dos personas, fusionar evaluación con frontend o backend según habilidades. Una persona debe ser responsable final de integración y entrega.

## Cortes de alcance

Si van tarde:

1. Mantener un perfil seleccionado manualmente, no inferencia automática de perfil.
2. Usar SQLite + búsqueda textual para la primera versión; añadir embeddings solo si el flujo está estable.
3. Implementar primero Ollama o un mock determinista de tests; no intentar tres proveedores a la vez.
4. Mostrar un grafo simple con datos reales de SQLite; no construir simulación 3D.
5. Ejecutar benchmark pequeño pero real, con ground truth claro.
6. Si Tauri empaquetado falla, usar localhost como fallback y documentar el límite.

## Checklist antes de entregar

- [ ] Repositorio público y URL correcta.
- [ ] README con instalación, ejecución y configuración.
- [ ] `.env.example` sin claves reales.
- [ ] Dataset/demo sintético incluido.
- [ ] Pruebas reproducibles y comando documentado.
- [ ] Resultados calculados por el código, no escritos manualmente.
- [ ] Capturas o video de respaldo.
- [ ] La app puede funcionar sin internet mediante modo local/demo.
- [ ] La UI distingue claramente datos de demo de datos reales.
- [ ] Se puede demostrar persistencia después de reiniciar.
- [ ] Se puede demostrar una actualización y un olvido/archivo.
- [ ] Se puede explicar el grafo y sus pesos.
- [ ] Se ha probado una consulta libre nueva.
- [ ] Entrega ByteArena completada antes del cierre.
