---
name: figuras-3d
description: Diseña y valida piezas, llaveros, logos multicolor y figurillas para imprimir en 3D FDM (build123d, STL/3MF, ElegooSlicer). Usar cuando se pida diseñar una pieza, soporte, caja, llavero, placa o logo en 3D, convertir un logo a STL/3MF, preparar una figurilla o malla para imprimir, revisar si un STL es imprimible o modificar un STL. Triggers in English - 3D print, STL, 3MF, keychain, bracket. Do NOT use for renders, animación ni assets de juegos.
---

# figuras-3d — de la idea a un archivo validado

Responder en español y sin jerga innecesaria. `SK` = carpeta de este archivo. Definir en cada llamada:
```bash
SK="$HOME/.claude/skills/figuras-3d"
C() { uv run -q "$SK/scripts/cad.py" "$@"; }            # build | check | medir | laminador
S() { uv run -q "$SK/scripts/stl.py" "$@"; }            # editar STL existentes
L() { uv run -q "$SK/scripts/logo3d.py" "$@"; }         # colores | hacer
P() { uv run -q "$SK/scripts/printer_profile.py" "$@"; } # status | set | tested | init
F() { uv run -q "$SK/scripts/figura.py" "$@"; }         # preparar | partir
```
Requiere `uv` y `potrace`. No usar el `python3` del sistema (build123d no admite 3.15).
No leer los `.py` de `scripts/`: la interfaz está aquí.

## Siempre
1. `P status` (perfil: cama, boquilla, holguras; lo `probado` gana). `NO_PROFILE` → `references/onboarding.md`.
2. Antes de modelar, preguntar solo lo que falte: uso, medidas críticas (¿con vernier?), cómo se fija,
   carga y ambiente. Para objetos cotidianos pedir **foto de referencia** (si es para medir, con cinta métrica).
3. Cotas de productos reales: buscarlas y anotar la fuente en el parámetro. No adivinar.
4. Guardar cada producto en `~/Documents/Projects/products/impresion-3d/<producto>/` y sumarlo a su `README.md`;
   nunca en temporales.

## Elegir ruta
| Pedido | Ruta |
|---|---|
| Soporte, caja, adaptador, display, llavero de texto | **Piezas** |
| Logo o dibujo de colores planos | **Logos** |
| STL descargado que hay que cambiar | `S` (abajo) |
| Diseño que el usuario quiere ver y ajustar en vivo | SolidCraft (activar en `/mcp`); validar su STL con `C check` |
| Personaje, busto, forma orgánica | **Figurillas** |

## Piezas
Orientación primero (cara plana abajo, carga a lo largo de las capas, sin voladizos > 45°). Modelar en
`<proyecto>/<nombre>/<nombre>.py`, con parámetros en MAYÚSCULAS arriba, y `C build <nombre>.py`.
Avanzar por fases (cuerpo → funciones → acabado), mostrando cada una en piezas complejas.
```python
from lib3d import *                       # todo build123d + lib3d
NOMBRE = "soporte"
resultado = part                          # Part o {"a": p1, "b": p2}; SALIDA = "separadas" | "placa" | "ambas"
ENSAMBLE = {"a": p1, "b": Pos(..) * p2}   # montadas: revisa choques
ENCAJES  = [("a", "b", HOLG["ajustado"], "xy")]   # obligatorio si dos piezas encajan
# COLORES = {"base": p1, "letras": p2}    # en vez de resultado: STL por color + 3MF (orden = extrusor)
```
lib3d: `caja caja_hueca tapa_para placa` · `corte_tornillo(m,largo,cabeza) corte_rosca_directa corte_inserto
corte_tuerca corte_iman corte_lagrima corte_ranura corte_colgador` (se restan; boca en z=0 hacia −Z) ·
`texto(t, tam, prof)` · `puntos_vesa matriz apoyar medidas` · `HOLG PARED EPS TORNILLO FIRMA`.
No envolver `fillet`/`chamfer` en `try` ni bajar radios a ciegas: buscar la causa.
Recetas en `references/recetas.md`; API de build123d en `references/build123d.md` (para algo no cubierto, Context7).

## Logos
1. `L colores logo.png` y mirar la imagen. Texto muy pequeño → quitarlo con `--recorte`.
2. `L hacer logo.png --nombre X --ancho 50 --color azul=#11324f:1.2 --color dorado=#c2a44f:2.0 [--argolla]
   [--base-forma contorno|rect|circulo] [--base 2.0] [--margen 2.5] [--salida carpeta]`
3. Revisar la vista (planta): que el texto se lea, no esté volteado y la base sea una sola pieza.
CANVAS: 4 colores por unidad, contando la base.
Al entregar un 3MF, avisar: el archivo solo asigna ranuras; **el material de cada ranura lo pone el slicer**.
Todas las usadas deben ser del mismo (p. ej. «Elegoo PLA Silk @ECC2»). Si sale «Selected nozzle temperatures are
incompatible», hay materiales mezclados: cambiar la ranura, no desactivar la restricción.

## Figurillas
Esta skill **no esculpe ni genera** personajes: parte de una malla (GLB/OBJ/STL) descargada o generada.
1. Origen y permiso de venta antes que nada (licencia del STL o del generador; personajes ajenos no se venden).
   Imagen→3D: opciones y términos en `~/Documents/Projects/tools/figuras-3d/ANALISIS.md` §5.
   No subir fotos del usuario ni de terceros a un servicio sin su visto bueno.
2. `F preparar modelo.glb --altura 100 [--base 3] [--corte 0.8] [--arriba y|z]` → reparada, a escala, con base.
   Mirar la vista: orientación correcta (si sale acostada, cambiar `--arriba`) y sin parches raros.
3. Si hay voladizos en cara, manos o frente: `F partir figura.stl --plano z=62 [--pernos 2] [--diametro 6]`
   (x= o y= para brazos). Salen mitades A y B, y los pernos aparte.
4. Detalle fino: con «paredes finas» alto, subir `--altura` o engrosar en Blender/MeshLab (aquí no se engruesa).
5. Ajustes: capa 0.08–0.12, soportes de árbol, sin soportes sobre el rostro. No se pasa el color del modelo:
   para multicolor, pintar en ElegooSlicer.

## Varias camas
Para separar por color sin torre de purga: `mf3.escribir_placas(ruta, [[(nombre, trimesh, extrusor, {ajustes})], ...], cama, proyecto=...)`
Sin `proyecto` (project_settings) las camas se pierden; tomar `proyecto_cc2.json` del ejemplo (2 filamentos PLA Silk).
Verificar con `elegooslicer --slice 0 --export-3mf salida.3mf entrada.3mf` y leer `Metadata/slice_info.config`.

(importar `scripts/mf3.py`; ejemplo en `~/Documents/Projects/products/impresion-3d/soporte-audifonos/camas.py`).

## STL existentes
`S info|reparar|apoyar|cara-abajo p.stl [out]` · `escalar --factor|--medida x=100` · `rotar --grados x=90` ·
`espejo --eje x` · `cortar p.stl prefijo --plano z=10` · `unir|restar|intersecar a.stl b.stl out.stl`.
Escalar también escala agujeros y encajes.

## Validar y entregar
- `GRAVE` = corregir antes de entregar (salida 2). Voladizo marcado: ¿puente apoyado en ambos lados? ≤ 5 mm limpio, ≤ 10 mm aceptable (sin medir aquí).
- «Paredes finas»: mirar el porcentaje; el mínimo suele ser un borde o una letra.
- `C medir p.stl x=10 z=3` para comprobar cotas con números. Ver el PNG solo la primera vez o si cambia la forma.
- Con 3MF, o antes de entregar algo para imprimir: `C laminador archivo` (ElegooSlicer sin interfaz).
- Entrega corta: ruta, medidas, gramos, orientación, 2–3 ajustes (`references/slicers.md`) y avisos pendientes.
- Nada está probado hasta imprimirlo: decirlo. Tras imprimir, guardar lo aprendido:
  `P tested deslizante 0.25 --material PLA --note "..."`.
- Si se va a vender: personajes y marcas ajenas requieren permiso.

## Referencias (solo si hacen falta)
`reglas-diseno.md` · `materials.md` · `hardware.md` · `slicers.md` · `recetas.md` · `build123d.md` ·
`probeta_holguras.py` (calibración de holguras) · notas del usuario: `reference_modelado_3d_imagen_a_stl.md` del vault.
