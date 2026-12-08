# Depuración difícil

- **No se reproduce:** juntar datos (logs, entradas, versión, dispositivo) antes de tocar código.
- **Varios componentes** (cliente → API → base, CI → build → despliegue): registrar qué entra y qué sale en cada frontera, correr una vez y localizar dónde se rompe. Luego investigar solo ese tramo.
- **Error en lo profundo:** seguir el valor malo hacia atrás hasta donde nace.
- **Comparar con algo que sí funciona** en el mismo repo y listar todas las diferencias.
- **Pruebas intermitentes:** esperar por una condición, nunca por un tiempo fijo.
- **Tres arreglos fallidos:** parar. El problema es la suposición o el diseño; explicárselo al usuario antes de intentar otro.
