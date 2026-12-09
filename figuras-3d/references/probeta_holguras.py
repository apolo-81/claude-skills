# Probeta de holguras: una placa con 6 agujeros rotulados y un perno de Ø8.
# Imprimir, probar el perno en cada agujero y guardar lo que funcione:
#   printer_profile.py tested ajustado 0.15 --material PLA --note "entra a mano"
from lib3d import *

NOMBRE = "probeta_holguras"
SALIDA = "placa"
D = 8.0                                              # diámetro nominal del perno
HOLGURAS = (0.05, 0.10, 0.15, 0.20, 0.25, 0.30)      # por lado
PASO, ANCHO, G = 14.0, 22.0, 5.0

largo = PASO * len(HOLGURAS) + 4
placa_ = caja(largo, ANCHO, G, r=2)
for i, h in enumerate(HOLGURAS):
    x = -largo / 2 + 2 + PASO * (i + 0.5)
    placa_ -= Pos(x, 3, G / 2) * Cylinder(D / 2 + h, G + 1)
    placa_ -= Pos(x, -6.5, G - 0.6) * texto(f"{round(h * 100):02d}", 5, 0.6 + EPS)   # centésimas de mm

perno = Pos(0, 0, 2) * Cylinder(8, 4) + Pos(0, 0, 4 + 6) * Cylinder(D / 2, 12)
perno = chamfer(perno.edges().group_by(Axis.Z)[-1], 0.6)

resultado = {"placa": placa_, "perno": Pos(0, ANCHO / 2 + 14, 0) * perno}
