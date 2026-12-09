"""3MF multicolor en formato nativo Orca/Bambu (lo que ElegooSlicer respeta) y verificación con el laminador.

Un objeto con una parte por color; cada parte lleva su extrusor (1, 2, 3...).
El formato de PrusaSlicer (Slic3r_PE_model.config) NO sirve: ElegooSlicer lo lee como una sola pieza.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np

_CT = ('<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
       '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
       '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
       '<Default Extension="config" ContentType="text/xml"/></Types>')
_REL = ('<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')


def _soldar(vertices, caras):
    """Une vértices que caen en el mismo punto y quita los triángulos que quedan sin área.
    Sin esto ElegooSlicer marca «non-manifold edges» en el 3MF aunque el STL salga bien."""
    puntos = np.round(np.asarray(vertices), 5).astype(np.float32)
    unicos, idx = np.unique(puntos, axis=0, return_inverse=True)
    f = idx.ravel()[np.asarray(caras)]
    f = f[(f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])]
    return unicos, f


def escribir(ruta: Path, titulo: str, partes: list, cama: list) -> None:
    """partes = [(nombre, trimesh), ...] en coordenadas comunes; el orden define el extrusor."""
    todos = np.vstack([m.vertices for _, m in partes])
    mn, mx = todos.min(0), todos.max(0)
    centro = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
    objetos, componentes, config = [], [], []
    for i, (nombre, m) in enumerate(partes, 1):
        pts, caras = _soldar(m.vertices - centro, m.faces)
        v = "".join(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in pts)
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in caras)
        objetos.append(f'<object id="{i}" type="model"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>')
        componentes.append(f'<component objectid="{i}"/>')
        config.append(f'<part id="{i}" subtype="normal_part"><metadata key="name" value={quoteattr(nombre)}/>'
                      f'<metadata key="extruder" value="{i}"/></part>')
    raiz = len(partes) + 1
    modelo = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" '
              'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
              'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">'
              '<metadata name="BambuStudio:3mfVersion">1</metadata><resources>' + "".join(objetos) +
              f'<object id="{raiz}" type="model"><components>{"".join(componentes)}</components></object></resources>'
              f'<build><item objectid="{raiz}" transform="1 0 0 0 1 0 0 0 1 {cama[0] / 2} {cama[1] / 2} 0" printable="1"/>'
              '</build></model>')
    ajustes = (f'<?xml version="1.0" encoding="UTF-8"?><config><object id="{raiz}">'
               f'<metadata key="name" value={quoteattr(titulo)}/><metadata key="extruder" value="1"/>'
               + "".join(config) + '</object></config>')
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _REL)
        z.writestr("3D/3dmodel.model", modelo)
        z.writestr("Metadata/model_settings.config", ajustes)


def _partes(ruta: Path) -> list[str]:
    """Extrusor de cada parte de un 3MF ('' si no declara partes)."""
    with zipfile.ZipFile(ruta) as z:
        if "Metadata/model_settings.config" not in z.namelist():
            return []
        cfg = z.read("Metadata/model_settings.config").decode("utf-8", "replace")
    out = []
    for bloque in re.findall(r"<part\b.*?</part>", cfg, re.S):
        e = re.search(r'key="extruder" value="(\d+)"', bloque)
        out.append(e.group(1) if e else "")
    return out


def verificar(ruta: Path) -> int:
    """Pasa el archivo por ElegooSlicer sin interfaz: medidas/manifold y, en 3MF, que conserve las partes."""
    app = Path(os.environ.get("ELEGOOSLICER", Path.home() / "AppImages" / "elegooslicer.appimage"))
    if not app.is_file():
        print(f"no encuentro ElegooSlicer en {app} (define ELEGOOSLICER)")
        return 1
    ruta = ruta.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        r = subprocess.run([str(app), "--info", str(ruta)], cwd=tmp, capture_output=True, text=True, timeout=180)
        datos = [l for l in r.stdout.splitlines() if re.match(r"\s*(size_[xyz]|manifold|number_of_parts|volume)\b", l)]
        print("\n".join(datos) or (r.stdout + r.stderr)[-600:])
        if r.returncode:
            print(f"GRAVE: ElegooSlicer --info salió con {r.returncode}")
            return 2
        if re.search(r"manifold = no|open_edges", r.stdout):
            print("GRAVE: malla con bordes abiertos según ElegooSlicer")
            return 2
        if ruta.suffix.lower() == ".3mf":
            salida = Path(tmp) / "ida_y_vuelta.3mf"
            subprocess.run([str(app), "--export-3mf", str(salida), str(ruta)], cwd=tmp, capture_output=True,
                           text=True, timeout=180)
            antes = _partes(ruta)
            despues = _partes(salida) if salida.is_file() else []
            print(f"extrusores por parte: enviado {antes} | leído por el laminador {despues}")
            if antes != despues:
                print("GRAVE: el laminador no conservó las partes")
                return 2
    return 0


def escribir_placas(ruta: Path, placas: list, cama: list, separacion: float = 8.0, proyecto: dict | None = None) -> None:
    """3MF con varias camas. placas = [[(nombre, trimesh, extrusor, {ajustes}), ...], ...]
    Cada malla ya en su orientación de impresión (z=0 abajo). Se acomodan en filas, centradas en su cama.
    ajustes = claves de Orca por objeto, p. ej. {"wall_loops": "4", "sparse_infill_density": "25%"}.
    proyecto = project_settings.config (impresora, proceso, filamentos). SIN él ElegooSlicer junta todo en una cama."""
    columnas = int(np.ceil(np.sqrt(len(placas))))
    mallas, grupos, items, config, camas = [], [], [], [], []
    total = sum(len(p) for p in placas)
    n = 0
    for k, placa in enumerate(placas):
        filas, x, y, alto = [[]], 0.0, 0.0, 0.0
        for pieza in placa:                      # acomodo por filas
            ancho, fondo = pieza[1].extents[:2]
            if x and x + ancho > cama[0] - 2 * separacion:
                filas.append([]); y += alto + separacion; x, alto = 0.0, 0.0
            filas[-1].append((pieza, x, y))
            x += ancho + separacion
            alto = max(alto, fondo)
        fondo_total = y + alto
        if fondo_total > cama[1]:
            raise ValueError(f"la cama {k + 1} no alcanza para sus piezas")
        origen = np.array([(k % columnas) * cama[0] * 1.2, -(k // columnas) * cama[1] * 1.2])
        instancias = []
        for fila in filas:
            ancho_fila = max(px + p[1].extents[0] for p, px, _ in fila)
            for (nombre, m, extrusor, ajustes), px, py in fila:
                n += 1
                raiz = total + n
                v = m.vertices - [m.bounds[:, 0].mean(), m.bounds[:, 1].mean(), m.bounds[0][2]]
                v, caras = _soldar(v, m.faces)
                vs = "".join(f'<vertex x="{a:.5f}" y="{b:.5f}" z="{c:.5f}"/>' for a, b, c in v)
                ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in caras)
                mallas.append(f'<object id="{n}" type="model"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object>')
                grupos.append(f'<object id="{raiz}" type="model"><components><component objectid="{n}"/></components></object>')
                cx = origen[0] + (cama[0] - ancho_fila) / 2 + px + m.extents[0] / 2
                cy = origen[1] + (cama[1] - fondo_total) / 2 + py + m.extents[1] / 2
                items.append(f'<item objectid="{raiz}" transform="1 0 0 0 1 0 0 0 1 {cx:.3f} {cy:.3f} 0" printable="1"/>')
                extra = "".join(f'<metadata key={quoteattr(c)} value={quoteattr(str(val))}/>' for c, val in ajustes.items())
                config.append(f'<object id="{raiz}"><metadata key="name" value={quoteattr(nombre)}/>'
                              f'<metadata key="extruder" value="{extrusor}"/>{extra}<part id="{n}" subtype="normal_part">'
                              f'<metadata key="name" value={quoteattr(nombre)}/><metadata key="extruder" value="{extrusor}"/></part></object>')
                instancias.append(f'<model_instance><metadata key="object_id" value="{raiz}"/>'
                                  f'<metadata key="instance_id" value="0"/><metadata key="identify_id" value="{100 + n}"/></model_instance>')
        camas.append(f'<plate><metadata key="plater_id" value="{k + 1}"/><metadata key="plater_name" value=""/>'
                     f'<metadata key="locked" value="false"/>{"".join(instancias)}</plate>')
    modelo = ('<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xml:lang="en-US" '
              'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
              'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021">'
              '<metadata name="Application">ElegooSlicer-1.5.3.5</metadata>'
              '<metadata name="BambuStudio:3mfVersion">1</metadata><resources>' + "".join(mallas + grupos) +
              '</resources><build>' + "".join(items) + '</build></model>')
    ajustes_xml = '<?xml version="1.0" encoding="UTF-8"?><config>' + "".join(config + camas) + '</config>'
    with zipfile.ZipFile(ruta, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _CT)
        z.writestr("_rels/.rels", _REL)
        z.writestr("3D/3dmodel.model", modelo)
        z.writestr("Metadata/model_settings.config", ajustes_xml)
        if proyecto:
            z.writestr("Metadata/project_settings.config", json.dumps(proyecto, indent=1))
