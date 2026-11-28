# 05 — Perfiles, permisos y privacidad

## Perfil no es solo un prompt

Cada perfil es una política ejecutable en backend. Debe incluir:

- categorías permitidas;
- categorías excluidas;
- tipo de memoria permitido;
- duración/TTL por categoría;
- ámbito de lectura/escritura;
- configuración de datos sensibles;
- máximo de recuerdos por recuperación;
- si exige confirmación antes de guardar.

## Ejemplos

### Travel Agent

Puede usar destinos, fechas, presupuesto y preferencias de viaje. La información de salud no se incorpora automáticamente; si la tarea de viaje la necesita (por ejemplo, una restricción que el usuario desea que se tenga en cuenta), debe existir consentimiento y una regla específica.

### Shopping Agent

Puede usar presupuesto, categorías de productos, preferencias de talla/estilo y restricciones de compra. Información académica no suele ser relevante. Preferencias temporales pueden tener TTL o pedir confirmación periódica.

### Tutor Agent

Puede utilizar materias, nivel de conocimiento, objetivos académicos y preferencias de aprendizaje. No necesita recuperar el presupuesto de viaje ni otros datos ajenos al aprendizaje.

### Health-context demo (solo datos ficticios)

La alergia a penicilina del ejemplo es información de salud sensible. Para una demo, usar un personaje ficticio, activar consentimiento explícito, limitar el recuerdo al perfil autorizado y bloquear su aparición en Travel/Shopping/Tutor salvo autorización expresa. No usar MEMORA como herramienta clínica ni generar recomendaciones médicas reales.

## Principios obligatorios

1. **Default deny:** si el perfil no permite una categoría, no guardar ni recuperar.
2. **Consentimiento:** datos sensibles no se guardan de forma silenciosa.
3. **Scope isolation:** un perfil no puede leer recuerdos privados de otro perfil salvo que el usuario marque explícitamente un recuerdo como compartido.
4. **Minimización:** no persistir toda la conversación por defecto; guardar solo los recuerdos aceptados.
5. **Transparencia:** mostrar por qué se almacenó, ignoró, actualizó o recuperó un dato.
6. **Control:** permitir revisar, exportar y eliminar los datos.
7. **Local-first:** por defecto, preferir proveedores locales. Antes de enviar datos a una API externa, indicarlo claramente.
8. **Secretos:** jamás enviar API keys al frontend ni incluirlas en logs, capturas o GitHub.

## Nota del ejemplo de hackathon

La frase «me mudé a Medellín, mi presupuesto es 2 millones y tengo alergia a la penicilina» es un escenario inventado para probar políticas. No usar información personal real del equipo. La alergia debe ser tratada como sensible, no como un dato irrelevante sin más: el contexto de la tarea y el consentimiento importan.
