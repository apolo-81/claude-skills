# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["build123d==0.13.*", "trimesh", "rtree", "matplotlib", "numpy", "scipy", "networkx", "lxml",
#                 "manifold3d", "mapbox-earcut", "shapely", "fast-simplification", "pillow"]
# ///
"""logo3d.py — imagen de colores planos -> placa o llavero multicolor (STL por color + 3MF por partes).

  uv run logo3d.py colores logo.png                      # colores dominantes, para armar --color
  uv run logo3d.py hacer logo.png --nombre marca --ancho 45 \
        --color azul=#1f3a93:1.2 --color dorado=#c9a227:2.0 [--argolla] [--recorte 0,0,800,720]

--color nombre=#rrggbb:relieve_mm  (repetible; la base es el extrusor 1 y cada color sigue en orden)
Requiere el binario `potrace`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageFilter
from shapely import affinity
from shapely.geometry import Point, Polygon, box, shape
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cad  # noqa: E402


def rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float)


def cargar(ruta: str, fondo: np.ndarray, recorte: str | None) -> np.ndarray:
    im = Image.open(ruta).convert("RGBA")
    base = Image.new("RGBA", im.size, tuple(int(v) for v in fondo) + (255,))
    base.alpha_composite(im)
    out = base.convert("RGB")
    if recorte:
        out = out.crop(tuple(int(v) for v in recorte.split(",")))
    return np.asarray(out, float)


def clasificar(a: np.ndarray, fondo: np.ndarray, colores: list[np.ndarray]) -> tuple[list[np.ndarray], float]:
    """Cada píxel de borde suavizado es una mezcla fondo+color, o sea que cae sobre la recta fondo->color.
    Se elige el color cuya recta lo explica mejor (la distancia directa confunde bordes oscuros con otro tono)."""
    p = a - fondo
    punt, alfa, resid = [], [], []
    for c in colores:
        d = c - fondo
        largo2 = float(d @ d) or 1.0
        t = np.clip((p @ d) / largo2, 0, 1.2)
        r = np.linalg.norm(p - t[..., None] * d, axis=2)
        alfa.append(t)
        resid.append(r)
        punt.append(r + 0.15 * np.abs(1 - t) * np.sqrt(largo2))
    idx = np.argmin(np.stack(punt), axis=0)
    t = np.take_along_axis(np.stack(alfa), idx[None], 0)[0]
    r = np.take_along_axis(np.stack(resid), idx[None], 0)[0]
    tinta = t >= 0.5
    sin_explicar = float(((r > 60) & (np.linalg.norm(p, axis=2) > 60)).mean())
    return [tinta & (idx == i) for i in range(len(colores))], sin_explicar


def vectorizar(mascara: np.ndarray, tmp: Path):
    """Máscara -> geometría shapely en píxeles ampliados x3. El GeoJSON de potrace YA trae Y hacia arriba."""
    im = Image.fromarray(mascara.astype(np.uint8) * 255).filter(ImageFilter.MedianFilter(3))
    im = im.resize((mascara.shape[1] * 3, mascara.shape[0] * 3), Image.LANCZOS)
    im.point(lambda v: 0 if v > 128 else 255).convert("1").save(tmp / "m.pbm")   # potrace traza lo negro
    subprocess.run(["potrace", "-b", "geojson", "-t", "20", "-a", "1.2", "-o", str(tmp / "m.json"),
                    str(tmp / "m.pbm")], check=True)
    g = json.loads((tmp / "m.json").read_text())
    return unary_union([shape(f["geometry"]).buffer(0) for f in g["features"]])


def poligonos(g) -> list:
    return [p for p in getattr(g, "geoms", [g]) if isinstance(p, Polygon) and not p.is_empty]


def extruir(g, alto: float, z: float) -> trimesh.Trimesh:
    piezas = [trimesh.creation.extrude_polygon(p, alto) for p in poligonos(g)]
    m = trimesh.util.concatenate(piezas)
    m.apply_translation([0, 0, z])
    return m


def hacer_base(dibujo, margen: float, forma: str):
    x0, y0, x1, y1 = dibujo.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if forma == "rect":
        return box(x0, y0, x1, y1).buffer(margen)
    if forma == "circulo":
        r = max(Point(cx, cy).distance(Point(p)) for g in poligonos(dibujo) for p in g.exterior.coords)
        return Point(cx, cy).buffer(r + margen, 128)
    for extra in (4, 6, 8, 12, 18):   # rellena entrantes hasta una sola placa sin cuellos de menos de 6 mm
        b = dibujo.buffer(margen + extra).buffer(-extra)
        if len(poligonos(b)) == 1 and len(poligonos(b.buffer(-3))) == 1:
            return Polygon(poligonos(b)[0].exterior)
    return dibujo.convex_hull.buffer(margen)


def poner_argolla(base, dibujo, d_ext: float, d_agujero: float):
    cx = (base.bounds[0] + base.bounds[2]) / 2
    corte = base.intersection(box(cx - 0.5, base.bounds[1], cx + 0.5, base.bounds[3]))
    arriba = corte.bounds[3]
    cy = arriba - 3.0 + d_ext / 2
    for _ in range(40):   # sube la oreja hasta que el agujero no toque el dibujo
        agujero = Point(cx, cy).buffer(d_agujero / 2, 64)
        if agujero.distance(dibujo) >= 1.2:
            break
        cy += 0.25
    unida = unary_union([base, Point(cx, cy).buffer(d_ext / 2, 128)]).difference(agujero)
    if len(poligonos(unida)) != 1:
        sys.exit("la argolla quedó separada de la base: sube el --margen o cambia --base-forma")
    return poligonos(unida)[0]


def cmd_colores(a) -> int:
    im = Image.open(a.imagen).convert("RGBA")
    im.thumbnail((400, 400))
    px = np.asarray(im).reshape(-1, 4)
    opacos = px[px[:, 3] > 200][:, :3]
    q = (opacos // 24) * 24 + 12
    unicos, n = np.unique(q, axis=0, return_counts=True)
    print(f"transparente: {100 * (1 - len(opacos) / len(px)):.0f}% | colores (aprox.) y % de lo opaco:")
    for i in np.argsort(-n)[:8]:
        real = opacos[(q == unicos[i]).all(1)].mean(0).astype(int)
        print("  #%02x%02x%02x  %.1f%%" % (*real, 100 * n[i] / len(opacos)))
    return 0


def cmd_hacer(a) -> int:
    nombres, tonos, relieves = [], [], []
    for spec in a.color:
        nombre, resto = spec.split("=")
        tono, alto = resto.split(":")
        nombres.append(nombre); tonos.append(rgb(tono)); relieves.append(float(alto))
    fondo = rgb(a.fondo)
    img = cargar(a.imagen, fondo, a.recorte)
    mascaras, sin_explicar = clasificar(img, fondo, tonos)
    if sin_explicar > 0.01:
        print(f"  ! {100 * sin_explicar:.1f}% de la imagen no coincide con ningún --color: ¿falta uno?")

    with tempfile.TemporaryDirectory() as tmp:
        geo = [vectorizar(m, Path(tmp)) for m in mascaras]
    for nombre, g in zip(nombres, geo):
        if g.is_empty:
            sys.exit(f"el color '{nombre}' no aparece en la imagen")
    x0, y0, x1, y1 = unary_union(geo).bounds
    margen_total = 2 * a.margen
    k = (a.ancho - margen_total) / (x1 - x0)
    if k <= 0:
        sys.exit("--ancho debe ser mayor que dos veces --margen")
    geo = [affinity.scale(affinity.translate(g, -x0, -y0), k, k, origin=(0, 0)) for g in geo]

    # sin solapes: el relieve más alto gana
    ocupado = Polygon()
    for i in sorted(range(len(geo)), key=lambda i: -relieves[i]):
        g = geo[i].difference(ocupado)
        geo[i] = unary_union([p for p in poligonos(g) if p.area >= a.area_min])
        ocupado = unary_union([ocupado, geo[i]])
    dibujo = ocupado
    base = hacer_base(dibujo, a.margen, a.base_forma)
    if a.argolla:
        base = poner_argolla(base, dibujo, a.argolla_diametro, a.agujero)

    mallas = {"base": extruir(base, a.base, 0)}
    for nombre, g, alto in zip(nombres, geo, relieves):
        mallas[nombre] = extruir(g, alto, a.base)
        fino = g.difference(g.buffer(-0.4).buffer(0.4)).area / g.area
        print(f"{nombre}: {len(poligonos(g))} regiones, relieve {alto} mm, {100 * fino:.1f}% del área con trazo < 0,8 mm")
        if fino > 0.08:
            print(f"  ! '{nombre}' tiene mucho trazo fino: agranda --ancho, quita texto pequeño o usa --recorte")
    salida = Path(a.salida or Path.cwd() / a.nombre).resolve()
    tintes = [(0.75, 0.75, 0.75)] + [tuple(t / 255) for t in tonos]
    return cad.publicar_colores(mallas, salida, a.nombre, a.material, a.sin_vista, tintes=tintes)


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("colores"); c.add_argument("imagen")
    h = sub.add_parser("hacer"); h.add_argument("imagen")
    h.add_argument("--nombre", required=True)
    h.add_argument("--color", action="append", required=True, help="nombre=#rrggbb:relieve_mm")
    h.add_argument("--ancho", type=float, default=60, help="ancho de la placa sin argolla (mm)")
    h.add_argument("--base", type=float, default=2.0, help="grosor de la base (mm)")
    h.add_argument("--margen", type=float, default=2.5)
    h.add_argument("--base-forma", choices=["contorno", "rect", "circulo"], default="contorno")
    h.add_argument("--argolla", action="store_true")
    h.add_argument("--argolla-diametro", type=float, default=13.0)
    h.add_argument("--agujero", type=float, default=5.5)
    h.add_argument("--area-min", type=float, default=0.3, help="descarta manchas menores (mm²)")
    h.add_argument("--fondo", default="#ffffff")
    h.add_argument("--recorte", help="x0,y0,x1,y1 en píxeles")
    h.add_argument("--salida")
    h.add_argument("--material", default=cad.PERFIL["material_por_defecto"])
    h.add_argument("--sin-vista", action="store_true")
    a = ap.parse_args()
    return cmd_colores(a) if a.cmd == "colores" else cmd_hacer(a)


if __name__ == "__main__":
    sys.exit(main())
