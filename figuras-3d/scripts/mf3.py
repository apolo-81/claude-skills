"""3MF multicolor en formato nativo Orca/Bambu (lo que ElegooSlicer respeta) y verificación con el laminador.

Un objeto con una parte por color; cada parte lleva su extrusor (1, 2, 3...).
El formato de PrusaSlicer (Slic3r_PE_model.config) NO sirve: ElegooSlicer lo lee como una sola pieza.
"""
from __future__ import annotations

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


def escribir(ruta: Path, titulo: str, partes: list, cama: list) -> None:
    """partes = [(nombre, trimesh), ...] en coordenadas comunes; el orden define el extrusor."""
    todos = np.vstack([m.vertices for _, m in partes])
    mn, mx = todos.min(0), todos.max(0)
    centro = np.array([(mn[0] + mx[0]) / 2, (mn[1] + mx[1]) / 2, mn[2]])
    objetos, componentes, config = [], [], []
    for i, (nombre, m) in enumerate(partes, 1):
        v = "".join(f'<vertex x="{x:.5f}" y="{y:.5f}" z="{z:.5f}"/>' for x, y, z in m.vertices - centro)
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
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
