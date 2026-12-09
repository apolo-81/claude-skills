# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["trimesh", "rtree", "matplotlib", "numpy", "scipy", "networkx", "lxml", "manifold3d",
#                 "mapbox-earcut", "shapely", "fast-simplification", "scikit-image"]
# ///
"""figura.py — prepara mallas orgánicas (figurillas, bustos) para FDM.

  uv run figura.py preparar modelo.glb --altura 100 [--base 3] [--corte 0.8] [--arriba y|z] [--salida carpeta]
  uv run figura.py partir   figura.stl --plano z=62 [--pernos 2] [--diametro 6] [--salida carpeta]

preparar: limpia y repara, escala a la altura pedida (mm, sin contar la base), aplana los pies y pone base.
partir:   corta por un plano, hace huecos en ambas mitades, orienta cada una con menos voladizo
          y genera los pernos aparte (acostados: así las capas no los parten).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import trimesh
import manifold3d as mf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cad  # noqa: E402
import printer_profile  # noqa: E402

HOLGURA = printer_profile.clearances(cad.PERFIL)["ajustado"]
CARAS_MAX = 400_000


def a_manifold(m: trimesh.Trimesh):
    man = mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                              tri_verts=np.asarray(m.faces, np.uint32)))
    return man if man.status() == mf.Error.NoError and not man.is_empty() else None


def de_manifold(man) -> trimesh.Trimesh:
    out = man.to_mesh()
    return trimesh.Trimesh(vertices=out.vert_properties[:, :3], faces=out.tri_verts, process=True)


def remallar(m: trimesh.Trimesh, paso: float) -> trimesh.Trimesh:
    """Último recurso: reconstruye la superficie por vóxeles. Cierra todo, pero redondea el detalle < paso."""
    from scipy import ndimage
    from skimage import measure
    v = m.voxelized(paso)
    lleno = np.pad(v.matrix, 3)
    lleno = ndimage.binary_closing(lleno, iterations=2) | lleno
    lleno = ndimage.binary_fill_holes(lleno)
    verts, caras, _, _ = measure.marching_cubes(ndimage.gaussian_filter(lleno.astype(float), 0.6), 0.5)
    out = trimesh.Trimesh((verts - 3) * paso + v.transform[:3, 3], caras, process=True)
    if out.volume < 0:
        out.invert()
    return out


def tapar(m: trimesh.Trimesh) -> trimesh.Trimesh:
    """Cierra agujeros de cualquier tamaño: un abanico desde el centro de cada borde abierto."""
    import networkx as nx
    sueltas = trimesh.grouping.group_rows(m.edges_sorted, require_count=1)
    if len(sueltas) == 0:
        return m
    borde = m.edges[sueltas]
    verts, caras = [m.vertices], [m.faces]
    total = len(m.vertices)
    for grupo in nx.connected_components(nx.Graph(borde.tolist())):
        lados = borde[np.isin(borde[:, 0], list(grupo))]
        verts.append(m.vertices[list(grupo)].mean(0)[None])
        caras.append(np.column_stack([lados[:, 1], lados[:, 0], np.full(len(lados), total)]))
        total += 1
    return trimesh.Trimesh(np.vstack(verts), np.vstack(caras), process=False)


def reparar(m: trimesh.Trimesh, paso: float) -> tuple[trimesh.Trimesh, list[str]]:
    """Repara cada cascarón por separado y los une: lo que ya estaba sano no pierde nada."""
    notas = []
    m.merge_vertices()
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    partes = list(m.split(only_watertight=False))
    mayor = max(p.area for p in partes)
    buenas = [p for p in partes if p.area > 0.002 * mayor]
    if len(buenas) < len(partes):
        notas.append(f"quité {len(partes) - len(buenas)} fragmento(s) diminuto(s)")
    total, tapadas, voxel = None, 0, 0
    for p in buenas:
        if not p.is_watertight:
            p = tapar(p)
            tapadas += 1
        trimesh.repair.fix_normals(p)
        man = a_manifold(p) if p.is_watertight and p.volume > 0 else None
        if man is None:
            p = remallar(p, paso)
            man = a_manifold(p)
            voxel += 1
            if man is None:
                sys.exit("no pude reparar la malla: arréglala en Blender o MeshLab")
        total = man if total is None else total + man
    if tapadas:
        notas.append(f"tapé agujeros en {tapadas} parte(s): revisa que no haya parches raros")
    if voxel:
        notas.append(f"{voxel} parte(s) remallada(s) por vóxeles de {paso:.2f} mm: pierden detalle y pueden quedar huecas; revisar")
    return de_manifold(total), notas


def terminar(m: trimesh.Trimesh, ruta: Path, vista_png: bool, notas: list[str]) -> int:
    t0 = time.time()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    m.export(ruta)
    info, avisos, grave = cad.analizar(cad.cargar_stl(ruta), ruta.name, cad.PERFIL["material_por_defecto"], "grave")
    png = None
    if vista_png:
        png = cad.VISTAS / f"{ruta.stem}_vista.png"
        cad.vista({ruta.stem: m}, png)
    print(f"STL: {ruta}")
    cad.informe([(info, notas + avisos)], [], png, t0)
    return 2 if grave else 0


def cmd_preparar(a) -> int:
    origen = Path(a.modelo)
    m = trimesh.load_mesh(origen, force="mesh")
    arriba = a.arriba or ("y" if origen.suffix.lower() in (".glb", ".gltf", ".obj") else "z")
    if arriba == "y":
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_scale((a.altura + a.corte) / m.extents[2])
    m.apply_translation([-m.bounds.mean(0)[0], -m.bounds.mean(0)[1], -m.bounds[0][2]])
    m, notas = reparar(m, a.voxel or max(a.altura / 350, 0.2))
    if len(m.faces) > CARAS_MAX:
        antes = len(m.faces)
        s = m.simplify_quadric_decimation(face_count=CARAS_MAX)
        if s.is_watertight:
            m = s
            notas.append(f"reducida de {antes} a {len(m.faces)} caras")
    man = a_manifold(m)
    if man is None:
        sys.exit("la malla reparada sigue sin ser sólida: prueba --voxel 0.4")
    z0 = float(m.bounds[0][2])
    if a.corte > 0:
        man = man.trim_by_plane((0, 0, 1), z0 + a.corte)
    man = man.translate((0, 0, -(z0 + a.corte)))
    if a.base > 0:
        figura = de_manifold(man)
        pies = figura.vertices[figura.vertices[:, 2] < 1.0][:, :2]
        centro = (pies.min(0) + pies.max(0)) / 2
        radio = float(np.linalg.norm(pies - centro, axis=1).max()) + 3.0
        radio = max(radio, a.altura * 0.18, float(np.linalg.norm(figura.center_mass[:2] - centro)) + 5.0)
        disco = mf.Manifold.cylinder(a.base, radio, radio - 0.6, 128).translate((centro[0], centro[1], -a.base))
        man = (man + disco).translate((0, 0, a.base))
        notas.append(f"base Ø{2 * radio:.0f} × {a.base:g} mm")
    out = de_manifold(man)
    salida = Path(a.salida) if a.salida else origen.parent
    return terminar(out, salida.resolve() / f"{origen.stem}_{a.altura:g}mm.stl", not a.sin_vista, notas)


def voladizo(m: trimesh.Trimesh) -> float:
    """Área que mira hacia abajo más de 45° y no apoya en la cama."""
    z = m.triangles[:, :, 2]
    colgando = (m.face_normals[:, 2] < -0.73) & (z.max(axis=1) > m.bounds[0][2] + 0.05)
    return float(m.area_faces[colgando].sum())


def puntos_para_pernos(m: trimesh.Trimesh, eje: int, valor: float, n: int, radio: float) -> list[np.ndarray]:
    """Centros dentro de la sección, a distancia segura del borde y lo más separados posible."""
    from shapely.geometry import Point
    normal = np.zeros(3); normal[eje] = 1
    corte = m.section(plane_origin=normal * valor, plane_normal=normal)
    if corte is None:
        sys.exit("el plano no toca la pieza")
    otros = [i for i in range(3) if i != eje]
    plano = trimesh.path.Path2D(entities=corte.entities, vertices=corte.vertices[:, otros])
    elegidos = []
    for poli in sorted(plano.polygons_full, key=lambda p: -p.area):
        zona = poli.buffer(-(radio + 1.2))
        if zona.is_empty:
            continue
        x0, y0, x1, y1 = zona.bounds
        cand = [np.array([x, y]) for x in np.linspace(x0, x1, 25) for y in np.linspace(y0, y1, 25)
                if zona.contains(Point(x, y))]
        if not cand:
            continue
        medio = np.array(zona.representative_point().coords[0])
        propios = [medio]
        if n > 1:
            propios = [max(cand, key=lambda c: np.linalg.norm(c - medio))]
            while len(propios) < n:
                lejos = max(cand, key=lambda c: min(np.linalg.norm(c - p) for p in propios))
                if min(np.linalg.norm(lejos - p) for p in propios) < 2 * radio + 1.5:
                    break
                propios.append(lejos)
        for p in propios:
            q = np.zeros(3); q[otros] = p; q[eje] = valor
            elegidos.append(q)
    return elegidos


def cmd_partir(a) -> int:
    origen = Path(a.modelo)
    m = cad.cargar_stl(origen)
    man = a_manifold(m)
    if man is None:
        sys.exit("la malla no es sólida: pásala primero por `preparar` o `stl.py reparar`")
    k, v = a.plano.split("=")
    eje, valor = "xyz".index(k.lower()), float(v)
    radio = a.diametro / 2
    fondo = a.diametro   # profundidad de cada hueco
    centros = puntos_para_pernos(m, eje, valor, a.pernos, radio + HOLGURA)
    normal = [0.0, 0.0, 0.0]; normal[eje] = 1.0
    arriba, abajo = man.split_by_plane(tuple(normal), valor)
    giro = {0: (0, 90, 0), 1: (-90, 0, 0), 2: (0, 0, 0)}[eje]   # lleva el eje del cilindro (Z) al eje del corte
    for c in centros:
        hueco = mf.Manifold.cylinder(2 * fondo, radio + HOLGURA, -1, 64, True).rotate(giro).translate(tuple(c))
        arriba, abajo = arriba - hueco, abajo - hueco
    salida = (Path(a.salida) if a.salida else origen.parent).resolve()
    notas = [] if centros else ["la sección es muy delgada para pernos: pegar a tope o elegir otro corte"]
    codigo = 0
    for nombre, parte, hacia in (("A", abajo, 1), ("B", arriba, -1)):   # hacia = normal exterior de la cara cortada
        original = de_manifold(parte)
        girada = original.copy()
        n = np.zeros(3); n[eje] = hacia
        girada.apply_transform(trimesh.geometry.align_vectors(n, [0, 0, -1]))
        p = min((girada, original), key=voladizo)   # empate: corte sobre la cama
        p.apply_translation([-p.bounds.mean(0)[0], -p.bounds.mean(0)[1], -p.bounds[0][2]])
        codigo = max(codigo, terminar(p, salida / f"{origen.stem}_{nombre}.stl", not a.sin_vista, list(notas)))
    if centros:
        largo = 2 * fondo - 0.6
        perno = mf.Manifold.cylinder(largo, radio, -1, 64, True).rotate((0, 90, 0))
        perno = perno.trim_by_plane((0, 0, 1), -radio * 0.8).translate((0, 0, radio * 0.8))
        todos = None
        for i in range(len(centros)):
            q = perno.translate((0, i * (a.diametro + 5), 0))
            todos = q if todos is None else todos + q
        ruta = salida / f"{origen.stem}_pernos.stl"
        de_manifold(todos).export(ruta)
        print(f"STL: {ruta} | {len(centros)} perno(s) Ø{a.diametro:g} × {largo:g} mm, holgura {HOLGURA} por lado")
    return codigo


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preparar"); p.add_argument("modelo")
    p.add_argument("--altura", type=float, required=True)
    p.add_argument("--base", type=float, default=3.0, help="grosor de la base redonda; 0 = sin base")
    p.add_argument("--corte", type=float, default=0.8, help="mm que se rebanan abajo para apoyar plano")
    p.add_argument("--arriba", choices=["y", "z"], help="eje vertical del original (glb/obj: y; stl: z)")
    p.add_argument("--voxel", type=float)
    c = sub.add_parser("partir"); c.add_argument("modelo")
    c.add_argument("--plano", required=True, help="x=.. | y=.. | z=..")
    c.add_argument("--pernos", type=int, default=2, help="por cada isla de la sección")
    c.add_argument("--diametro", type=float, default=6.0)
    for s in (p, c):
        s.add_argument("--salida")
        s.add_argument("--sin-vista", action="store_true")
    a = ap.parse_args()
    return cmd_preparar(a) if a.cmd == "preparar" else cmd_partir(a)


if __name__ == "__main__":
    sys.exit(main())
