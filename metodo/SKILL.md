---
name: metodo
description: "Método de trabajo propio: causa raíz antes de arreglar, verificar antes de dar por terminado y acordar el diseño antes de construir algo nuevo. Usar al depurar un error raro o intermitente, en una lluvia de ideas o un plan de implementación, al construir una función o producto nuevo, o en cambios de varios pasos. No usar en preguntas, ajustes pequeños ni tareas mecánicas."
---

# Método

Las tareas pequeñas y claras se hacen directo, sin ceremonia.

## Fallos: causa antes que arreglo
1. Leer el error completo y reproducirlo.
2. Revisar qué cambió.
3. Decir la hipótesis («pasa X porque Y») y probarla con el cambio más chico posible.
4. Arreglar el origen, no el síntoma. Una cosa a la vez.

Si no se reproduce, cruza varios componentes o ya fallaron dos arreglos: leer `references/depurar.md`.

## Algo nuevo: acordar antes de construir
1. Mirar lo que ya existe en el proyecto.
2. Preguntar solo lo que no se pueda deducir y cambie el resultado.
3. Proponer en pocas líneas qué se hará, qué queda fuera y la recomendación. Esperar el visto bueno.

Si son varios pasos que dependen entre sí o varios archivos o servicios: leer `references/planes.md`.

## Antes de decir «listo»
- Correr ahora la comprobación que lo demuestra (pruebas, build, la pantalla, la respuesta del servidor) y leer su salida.
- Bug: repetir el caso que fallaba. Cuando haya pruebas en el proyecto, dejar una que falle sin el arreglo.
- Reportar tal cual: qué se verificó, qué falló y qué quedó sin probar. Sin «debería funcionar».
