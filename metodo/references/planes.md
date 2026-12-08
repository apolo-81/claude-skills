# Plan de varios pasos

Escribirlo en un archivo del proyecto (sobrevive a `/clear` y a la compactación):

1. **Objetivo y fuera de alcance**, en dos líneas.
2. **Restricciones:** datos reales en producción, compatibilidad, lo que el usuario ya decidió.
3. **Tareas** en orden, cada una pequeña y comprobable por sí sola: archivos que toca, qué hace y cómo se verifica.
4. **Riesgos y vuelta atrás:** migraciones, respaldo previo, despliegue.

Al ejecutar: una tarea, verificarla, marcarla, seguir. Si el plan resulta equivocado, corregirlo en el archivo y avisar.
Revisar el diff completo antes de entregar. Subagentes solo si el usuario los pide.
