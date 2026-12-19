"""Piezas para impresión 3D: plantillas paramétricas de OpenSCAD y revisión del STL con reglas de impresión FDM.

Una pieza que se imprime tiene que salir bien a la primera: paredes de al menos 1.2 mm (tres pasadas de una boquilla de
0.4), holguras de 0.2 a 0.4 mm entre partes que encajan, voladizos de menos de 45° o con soporte, y que quepa en la cama
de la impresora. El modelo elige una plantilla y sus medidas en milímetros; el programa valida las medidas, genera el
.scad, lo convierte a .stl con OpenSCAD y revisa el STL: medidas reales, si es hermético (sin agujeros en la malla),
volumen, área de voladizos y un estimado de gramos de filamento.
"""
from __future__ import annotations

import glob
import shutil
import struct
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

PARED_MINIMA = 1.2       # mm
DETALLE_MINIMO = 0.8     # mm
CAMA = (220.0, 220.0, 250.0)   # mm, impresora de cama común (Ender 3 y similares)
DENSIDAD_PLA = 1.24      # g/cm³

PLANTILLAS: dict[str, dict] = {
    "soporte_celular": {
        "descripcion": "Base inclinada para celular, con ranura para el cable.",
        "parametros": {"ancho": 70.0, "grosor_celular": 11.0, "angulo": 65.0, "pared": 3.0, "profundidad": 80.0},
        "scad": """
ancho = {ancho}; grosor_celular = {grosor_celular}; angulo = {angulo}; pared = {pared}; profundidad = {profundidad};
$fn = 64;
difference() {{
  union() {{
    cube([ancho, profundidad, pared]);                                   // base
    translate([0, profundidad * 0.25, 0]) rotate([90 - angulo, 0, 0])
      cube([ancho, pared, profundidad * 0.9]);                           // respaldo inclinado
    translate([0, profundidad * 0.25 - grosor_celular - pared, 0])
      cube([ancho, pared, pared + 12]);                                  // tope delantero
  }}
  translate([ancho / 2 - 6, -1, -1]) cube([12, profundidad + 2, pared + 2]);   // ranura del cable
}}
"""},
    "caja_con_tapa": {
        "descripcion": "Caja rectangular con tapa que encaja (dos piezas, una al lado de la otra).",
        "parametros": {"largo": 80.0, "ancho": 60.0, "alto": 40.0, "pared": 2.0, "holgura": 0.3, "radio": 3.0},
        "scad": """
largo = {largo}; ancho = {ancho}; alto = {alto}; pared = {pared}; holgura = {holgura}; radio = {radio};
$fn = 48;
module redondeada(l, a, h, r) {{ hull() for (x = [r, l - r], y = [r, a - r]) translate([x, y, 0]) cylinder(r = r, h = h); }}
difference() {{
  redondeada(largo, ancho, alto, radio);
  translate([pared, pared, pared]) redondeada(largo - 2 * pared, ancho - 2 * pared, alto, max(0.5, radio - pared));
}}
translate([largo + 10, 0, 0]) union() {{
  redondeada(largo, ancho, pared, radio);
  translate([pared + holgura, pared + holgura, pared])
    difference() {{
      redondeada(largo - 2 * (pared + holgura), ancho - 2 * (pared + holgura), 6, max(0.5, radio - pared));
      translate([pared, pared, -1]) redondeada(largo - 4 * pared - 2 * holgura, ancho - 4 * pared - 2 * holgura, 8, 0.5);
    }}
}}
"""},
    "placa_con_texto": {
        "descripcion": "Placa con texto en relieve (letreros, llaveros, nombres).",
        "parametros": {"texto": "FORJA", "largo": 90.0, "alto": 30.0, "grosor": 3.0, "tamano_letra": 14.0, "relieve": 1.2,
                       "agujero": 4.0},
        "scad": """
largo = {largo}; alto = {alto}; grosor = {grosor}; tamano_letra = {tamano_letra}; relieve = {relieve}; agujero = {agujero};
$fn = 48;
difference() {{
  hull() for (x = [alto / 2, largo - alto / 2]) translate([x, alto / 2, 0]) cylinder(d = alto, h = grosor);
  if (agujero > 0) translate([alto / 2, alto / 2, -1]) cylinder(d = agujero, h = grosor + 2);
}}
translate([largo / 2 + (agujero > 0 ? alto / 4 : 0), alto / 2, grosor])
  linear_extrude(relieve) text("{texto}", size = tamano_letra, halign = "center", valign = "center", font = "Liberation Sans:style=Bold");
"""},
    "gancho_pared": {
        "descripcion": "Gancho para pared con dos agujeros para tornillo.",
        "parametros": {"ancho": 20.0, "alto": 60.0, "grosor": 5.0, "salida": 30.0, "tornillo": 4.0},
        "scad": """
ancho = {ancho}; alto = {alto}; grosor = {grosor}; salida = {salida}; tornillo = {tornillo};
$fn = 48;
difference() {{
  cube([ancho, grosor, alto]);
  for (z = [alto * 0.3, alto * 0.75]) translate([ancho / 2, -1, z]) rotate([-90, 0, 0]) cylinder(d = tornillo, h = grosor + 2);
}}
translate([0, 0, 0]) cube([ancho, salida, grosor]);
translate([0, salida - grosor, 0]) cube([ancho, grosor, grosor * 3]);
"""},
    "organizador": {
        "descripcion": "Organizador de escritorio con celdas (filas x columnas).",
        "parametros": {"columnas": 3, "filas": 2, "celda": 30.0, "alto": 35.0, "pared": 1.6},
        "scad": """
columnas = {columnas}; filas = {filas}; celda = {celda}; alto = {alto}; pared = {pared};
difference() {{
  cube([columnas * celda + pared, filas * celda + pared, alto]);
  for (i = [0 : columnas - 1], j = [0 : filas - 1])
    translate([pared + i * celda, pared + j * celda, pared]) cube([celda - pared, celda - pared, alto]);
}}
"""},
}


def validar(nombre: str, parametros: dict) -> list[str]:
    if nombre not in PLANTILLAS:
        return [f"No existe la plantilla '{nombre}'. Hay: {', '.join(PLANTILLAS)}."]
    p = []
    base = PLANTILLAS[nombre]["parametros"]
    datos = {**base, **parametros}
    for k in parametros:
        if k not in base:
            p.append(f"'{k}' no es un parámetro de {nombre} ({', '.join(base)}).")
    for k, v in datos.items():
        if isinstance(base.get(k), (int, float)) and not isinstance(v, (int, float)):
            p.append(f"'{k}' debe ser un número (mm).")
        elif isinstance(v, (int, float)) and v <= 0 and k not in ("agujero",):
            p.append(f"'{k}' debe ser mayor que 0.")
    for k in ("pared", "grosor"):
        if isinstance(datos.get(k), (int, float)) and datos[k] < PARED_MINIMA:
            p.append(f"'{k}' = {datos[k]} mm es muy delgado: mínimo {PARED_MINIMA} mm (3 pasadas de 0.4 mm).")
    if "holgura" in datos and not 0.15 <= float(datos["holgura"]) <= 0.6:
        p.append(f"'holgura' = {datos['holgura']} mm: usa entre 0.2 y 0.4 mm para que encaje sin quedar floja.")
    if "relieve" in datos and float(datos["relieve"]) < DETALLE_MINIMO:
        p.append(f"'relieve' = {datos['relieve']} mm no se notará: mínimo {DETALLE_MINIMO} mm.")
    if "texto" in datos and (not str(datos["texto"]).strip() or any(c in str(datos["texto"]) for c in '"\\')):
        p.append("'texto' no puede estar vacío ni llevar comillas o diagonales invertidas.")
    if "tamano_letra" in datos and float(datos["tamano_letra"]) < 5:
        p.append("'tamano_letra' menor a 5 mm sale ilegible en impresión FDM.")
    return p


def scad(nombre: str, parametros: dict) -> str:
    problemas = validar(nombre, parametros)
    if problemas:
        raise ValueError(" | ".join(problemas))
    datos = {**PLANTILLAS[nombre]["parametros"], **parametros}
    cabeza = f"// Generado por Mi IA: {nombre} — {PLANTILLAS[nombre]['descripcion']}\n// Medidas en milímetros.\n"
    return cabeza + PLANTILLAS[nombre]["scad"].format(**datos)


def buscar_openscad(preferida: str = "") -> str:
    if preferida and Path(preferida).is_file():
        return preferida
    encontrado = shutil.which("openscad")
    if encontrado:
        return encontrado
    candidatos = glob.glob(r"C:\Program Files\OpenSCAD*\openscad.exe") + glob.glob(r"C:\Program Files\OpenSCAD\openscad.com")
    return sorted(candidatos)[-1] if candidatos else ""


def a_stl(archivo_scad: str | Path, salida: str | Path, openscad: str = "", segundos: int = 300) -> tuple[bool, str]:
    exe = openscad or buscar_openscad()
    if not exe:
        return False, ("No encontré OpenSCAD. Instálalo gratis (https://openscad.org/downloads.html o "
                       "winget install OpenSCAD.OpenSCAD) y vuelve a intentar.")
    r = subprocess.run([exe, "-o", str(salida), str(archivo_scad)], capture_output=True, text=True, timeout=segundos)
    if r.returncode != 0 or not Path(salida).exists():
        return False, f"OpenSCAD no pudo generar el STL: {(r.stderr or r.stdout)[-600:]}"
    return True, (r.stderr or "")[-300:]


# ---------------------------------------------------------------------------- análisis del STL
def leer_stl(ruta: str | Path) -> np.ndarray:
    """Triángulos (n, 3, 3) en mm, de un STL binario o de texto."""
    datos = Path(ruta).read_bytes()
    if datos[:5].lower() == b"solid" and b"facet" in datos[:400]:
        vertices = [list(map(float, l.split()[1:4])) for l in datos.decode("utf-8", "replace").splitlines() if l.strip().startswith("vertex")]
        return np.array(vertices, dtype=np.float64).reshape(-1, 3, 3)
    n = struct.unpack("<I", datos[80:84])[0]
    reg = np.frombuffer(datos[84:84 + n * 50], dtype=np.dtype([("normal", "<f4", 3), ("v", "<f4", (3, 3)), ("attr", "<u2")]))
    return reg["v"].astype(np.float64)


def escribir_stl(triangulos: np.ndarray, ruta: str | Path) -> None:
    tri = np.asarray(triangulos, dtype=np.float32)
    normales = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normales /= np.maximum(np.linalg.norm(normales, axis=1, keepdims=True), 1e-12)
    with open(ruta, "wb") as f:
        f.write(b"Mi IA STL".ljust(80, b" "))
        f.write(struct.pack("<I", len(tri)))
        for nrm, t in zip(normales, tri):
            f.write(struct.pack("<12fH", *nrm, *t.ravel(), 0))


@dataclass
class RevisionPieza:
    ok: bool
    dimensiones: tuple[float, float, float] = (0, 0, 0)
    triangulos: int = 0
    hermetica: bool = False
    aristas_abiertas: int = 0
    volumen_cm3: float = 0.0
    voladizo_cm2: float = 0.0
    gramos_aprox: float = 0.0
    problemas: list[str] = field(default_factory=list)

    def texto(self) -> str:
        x, y, z = self.dimensiones
        cabeza = (f"Pieza: {x:.1f} × {y:.1f} × {z:.1f} mm · {self.triangulos} triángulos · "
                  f"{'hermética' if self.hermetica else f'NO hermética ({self.aristas_abiertas} aristas abiertas)'} · "
                  f"{self.volumen_cm3:.1f} cm³ · ~{self.gramos_aprox:.0f} g de PLA (relleno 20 %)")
        return cabeza + ("\n" + "\n".join(f"- {p}" for p in self.problemas) if self.problemas else "\n- Lista para imprimir.")


def revisar_stl(ruta: str | Path, cama: tuple[float, float, float] = CAMA) -> RevisionPieza:
    tri = leer_stl(ruta)
    rev = RevisionPieza(False, triangulos=len(tri))
    if not len(tri):
        rev.problemas.append("el STL está vacío")
        return rev
    puntos = tri.reshape(-1, 3)
    minimo, maximo = puntos.min(axis=0), puntos.max(axis=0)
    rev.dimensiones = tuple(round(float(x), 2) for x in (maximo - minimo))
    # hermética: cada arista la comparten exactamente dos triángulos
    claves = np.round(puntos / 1e-4).astype(np.int64).reshape(-1, 3, 3)
    aristas = {}
    for t in claves:
        a, b, c = (tuple(v) for v in t)
        for e in ((a, b), (b, c), (c, a)):
            k = (e[0], e[1]) if e[0] <= e[1] else (e[1], e[0])
            aristas[k] = aristas.get(k, 0) + 1
    rev.aristas_abiertas = sum(1 for n in aristas.values() if n != 2)
    rev.hermetica = rev.aristas_abiertas == 0
    # volumen (teorema de la divergencia) y voladizos
    v0, v1, v2 = tri[:, 0], tri[:, 1], tri[:, 2]
    volumen = abs(np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum()) / 6.0
    rev.volumen_cm3 = round(volumen / 1000.0, 2)
    normales = np.cross(v1 - v0, v2 - v0)
    areas = np.linalg.norm(normales, axis=1) / 2
    nz = normales[:, 2] / np.maximum(np.linalg.norm(normales, axis=1), 1e-12)
    altura = tri[:, :, 2].mean(axis=1) - minimo[2]
    voladizo = (nz < -0.7071) & (altura > 0.3)      # mira hacia abajo más de 45° y no está en la cama
    rev.voladizo_cm2 = round(float(areas[voladizo].sum()) / 100.0, 2)
    # gramos: paredes y techos completos + 20 % de relleno ≈ 35 % del volumen sólido en piezas pequeñas
    rev.gramos_aprox = round(rev.volumen_cm3 * DENSIDAD_PLA * 0.35, 1)
    if not rev.hermetica:
        rev.problemas.append(f"la malla tiene {rev.aristas_abiertas} aristas abiertas: el laminador puede fallar (repárala en Blender o PrusaSlicer)")
    if any(d > c for d, c in zip(sorted(rev.dimensiones[:2]) + [rev.dimensiones[2]], sorted(cama[:2]) + [cama[2]])):
        rev.problemas.append(f"no cabe en una cama de {cama[0]:.0f} × {cama[1]:.0f} × {cama[2]:.0f} mm")
    if min(rev.dimensiones) < PARED_MINIMA:
        rev.problemas.append(f"una dimensión mide {min(rev.dimensiones)} mm: demasiado delgada para imprimir")
    if rev.voladizo_cm2 > 1.0:
        rev.problemas.append(f"{rev.voladizo_cm2} cm² en voladizo de más de 45°: activa soportes o gira la pieza")
    rev.ok = not rev.problemas
    return rev


def caja_stl(x: float, y: float, z: float, abierta: bool = False) -> np.ndarray:
    """Triángulos de una caja (para pruebas y para piezas simples sin OpenSCAD)."""
    v = np.array([[0, 0, 0], [x, 0, 0], [x, y, 0], [0, y, 0], [0, 0, z], [x, 0, z], [x, y, z], [0, y, z]], dtype=float)
    caras = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6),
             (3, 0, 4), (3, 4, 7)]
    if abierta:
        caras = caras[:-2]
    return v[np.array(caras)]
