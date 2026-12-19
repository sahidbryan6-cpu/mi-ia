"""La escena como descripción JSON: el modelo describe, el programa valida y resuelve las plantillas.

Ejemplo (una botella de agua en fondo claro, foto de producto):

    {"nombre": "botella-agua",
     "objetos": [{"tipo": "revolucion", "nombre": "botella",
                  "perfil": [[0, 0], [0.034, 0], [0.036, 0.01], [0.036, 0.16], [0.014, 0.205], [0.014, 0.23], [0, 0.23]],
                  "material": {"preset": "vidrio", "color": "#dff3ff"}}],
     "principal": "botella",
     "luces": "producto_suave",
     "camara": {"lente": "producto_100", "angulo": "tres_cuartos", "encuadre": "centro", "llenado": 0.7},
     "fondo": {"tipo": "ciclorama", "color": "#f2f2f2"},
     "render": {"calidad": "revision", "formato": "retrato", "look": "contraste"}}

`resolver` convierte los nombres en números (posiciones de luz, potencia, colores lineales, lente, resolución) para que
el constructor que corre en Blender no tenga que saber de plantillas.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from . import presets as P

TIPOS = {"primitiva", "caja_redondeada", "revolucion", "texto3d", "importar"}
FORMAS = {"cubo", "esfera", "cilindro", "cono", "toro", "plano", "icosfera"}


class ErrorEscena(ValueError):
    pass


def validar(spec: dict) -> list[str]:
    p = []
    if not isinstance(spec, dict):
        return ["La escena debe ser un objeto JSON."]
    objetos = spec.get("objetos")
    if not isinstance(objetos, list) or not objetos:
        p.append("Falta 'objetos' (al menos uno).")
        objetos = []
    nombres = set()
    for i, o in enumerate(objetos, 1):
        if not isinstance(o, dict):
            p.append(f"Objeto {i}: debe ser un objeto JSON.")
            continue
        t = o.get("tipo")
        if t not in TIPOS:
            p.append(f"Objeto {i}: tipo '{t}' no válido. Usa: {', '.join(sorted(TIPOS))}.")
        if t == "primitiva" and o.get("forma", "cubo") not in FORMAS:
            p.append(f"Objeto {i}: forma '{o.get('forma')}' no válida. Usa: {', '.join(sorted(FORMAS))}.")
        if t == "revolucion":
            perfil = o.get("perfil")
            if not isinstance(perfil, list) or len(perfil) < 3 or not all(isinstance(x, list | tuple) and len(x) == 2 for x in perfil):
                p.append(f"Objeto {i}: 'perfil' debe ser una lista de al menos 3 puntos [radio, altura] en metros.")
            elif any(float(r) < 0 for r, _ in perfil):
                p.append(f"Objeto {i}: un radio del perfil es negativo.")
        if t == "importar":
            ruta = o.get("ruta", "")
            if not ruta or Path(ruta).suffix.lower() not in (".glb", ".gltf", ".obj", ".stl", ".fbx", ".blend"):
                p.append(f"Objeto {i}: 'ruta' debe ser un archivo .glb, .gltf, .obj, .stl, .fbx o .blend.")
            elif not Path(ruta).exists():
                p.append(f"Objeto {i}: no existe el archivo {ruta}.")
        if t == "texto3d" and not str(o.get("texto", "")).strip():
            p.append(f"Objeto {i}: falta 'texto'.")
        mat = o.get("material", {})
        if isinstance(mat, dict) and mat.get("preset") and mat["preset"] not in P.MATERIALES:
            p.append(f"Objeto {i}: material '{mat['preset']}' no existe. Hay: {', '.join(P.MATERIALES)}.")
        if isinstance(mat, dict) and mat.get("textura") and not Path(mat["textura"]).exists():
            p.append(f"Objeto {i}: no existe la textura {mat['textura']}.")
        nombres.add(o.get("nombre", t))
    if spec.get("principal") and spec["principal"] not in nombres:
        p.append(f"'principal' ({spec['principal']}) no es el nombre de ningún objeto.")
    if spec.get("luces", "estudio_tres_puntos") not in P.LUCES and not isinstance(spec.get("luces"), list):
        p.append(f"Plantilla de luces '{spec.get('luces')}' no existe. Hay: {', '.join(P.LUCES)}.")
    cam = spec.get("camara", {})
    if cam.get("lente", "producto_100") not in P.LENTES and not isinstance(cam.get("lente"), int | float):
        p.append(f"Lente '{cam.get('lente')}' no existe. Hay: {', '.join(P.LENTES)} (o un número en mm).")
    if cam.get("angulo", "tres_cuartos") not in P.ANGULOS:
        p.append(f"Ángulo '{cam.get('angulo')}' no existe. Hay: {', '.join(P.ANGULOS)}.")
    if cam.get("encuadre", "centro") not in P.ENCUADRES:
        p.append(f"Encuadre '{cam.get('encuadre')}' no existe. Hay: {', '.join(P.ENCUADRES)}.")
    r = spec.get("render", {})
    if r.get("calidad", "borrador") not in P.CALIDADES:
        p.append(f"Calidad '{r.get('calidad')}' no existe. Hay: {', '.join(P.CALIDADES)}.")
    if r.get("formato", "cuadrado") not in P.FORMATOS:
        p.append(f"Formato '{r.get('formato')}' no existe. Hay: {', '.join(P.FORMATOS)}.")
    if r.get("look", "contraste") not in P.LOOKS:
        p.append(f"Look '{r.get('look')}' no existe. Hay: {', '.join(P.LOOKS)}.")
    f = spec.get("fondo", {})
    if f.get("tipo", "ciclorama") not in P.FONDOS:
        p.append(f"Fondo '{f.get('tipo')}' no existe. Hay: {', '.join(P.FONDOS)}.")
    if f.get("tipo") == "hdri" and not Path(f.get("archivo", "")).exists():
        p.append("Fondo hdri: falta 'archivo' (.hdr o .exr) o no existe.")
    return p


def _material(m: dict | str | None) -> dict:
    if isinstance(m, str):
        m = {"preset": m}
    m = dict(m or {})
    base = dict(P.MATERIALES.get(m.pop("preset", "plastico_mate"), {}))
    base.update(m)
    base["color"] = P.hex_a_rgb(base.get("color", "#cccccc")) if isinstance(base.get("color"), str) else base.get("color")
    return base


def resolver(spec: dict) -> dict:
    """Convierte nombres de plantillas en números. Lanza ErrorEscena con todos los problemas si no es válida."""
    problemas = validar(spec)
    if problemas:
        raise ErrorEscena("La escena tiene problemas: " + " | ".join(problemas))
    s = copy.deepcopy(spec)
    for o in s["objetos"]:
        if "material" in o or o["tipo"] != "importar":
            o["material"] = _material(o.get("material"))
    plantilla = P.LUCES[s.get("luces", "estudio_tres_puntos")] if isinstance(s.get("luces", "estudio_tres_puntos"), str) else {
        "luces": s["luces"], "ambiente": s.get("ambiente", 0.1)}
    lista = []
    for l in plantilla["luces"]:
        l = dict(l)
        l["rgb"] = P.hex_a_rgb(l["color"]) if "color" in l else P.kelvin_a_rgb(s.get("temperatura") or l.get("temperatura", 5600))
        l["w_base"] = P.POTENCIA_BASE_W
        lista.append(l)
    cam_in = s.get("camara", {})
    acimut, elevacion = P.ANGULOS[cam_in.get("angulo", "tres_cuartos")]
    lente = cam_in.get("lente", "producto_100")
    cam = {"lente": P.LENTES.get(lente, lente) if isinstance(lente, str) else float(lente),
           "acimut": acimut + float(cam_in.get("girar", 0)), "elevacion": elevacion + float(cam_in.get("subir", 0)),
           "llenado": float(cam_in.get("llenado", 0.75)), "desplazamiento": list(P.ENCUADRES[cam_in.get("encuadre", "centro")]),
           "profundidad_de_campo": bool(cam_in.get("profundidad_de_campo", False)), "apertura": float(cam_in.get("apertura", 2.8))}
    r_in = s.get("render", {})
    calidad = dict(P.CALIDADES[r_in.get("calidad", "borrador")])
    fw, fh = P.FORMATOS[r_in.get("formato", "cuadrado")]
    lado = int(r_in.get("lado_mayor", calidad["lado_mayor"]))
    ancho, alto = (lado, round(lado * fh / fw)) if fw >= fh else (round(lado * fw / fh), lado)
    f = dict(s.get("fondo", {"tipo": "ciclorama"}))
    tipo_fondo = f.get("tipo", "ciclorama")
    f["color_lineal"] = P.hex_a_rgb(f.get("color", "#f2f2f2" if tipo_fondo == "ciclorama" else "#111111"))
    render = {"muestras": int(r_in.get("muestras", calidad["muestras"])), "ruido": calidad["ruido"], "rebotes": calidad["rebotes"],
              "ancho": ancho - ancho % 2, "alto": alto - alto % 2, "formato": [fw, fh], "transparente": tipo_fondo == "transparente",
              "look": P.LOOKS[r_in.get("look", "contraste")], "exposicion": float(r_in.get("exposicion", 0.0)),
              "gpu": bool(r_in.get("gpu", False))}
    ambiente_tipo = "cielo" if plantilla.get("cielo") or tipo_fondo == "cielo" else (f.get("archivo") if tipo_fondo == "hdri" else "color")
    ambiente_color = f["color_lineal"] if tipo_fondo in ("color",) else (0.0, 0.0, 0.0) if tipo_fondo == "piso_reflejante" else (0.8, 0.8, 0.8)
    return {"nombre": s.get("nombre", "escena"), "objetos": s["objetos"], "principal": s.get("principal"),
            "luces": lista, "intensidad": float(s.get("intensidad", 1.0)), "camara": cam, "render": render, "fondo": f,
            "ambiente_tipo": ambiente_tipo, "ambiente_fuerza": float(s.get("ambiente", plantilla.get("ambiente", 0.1))),
            "ambiente_color": ambiente_color, "solo_medir": bool(s.get("solo_medir", False))}


PLANTILLA = Path(__file__).with_name("plantilla_blender.py")


def script(resuelto: dict, png: str | Path, informe: str | Path, blend: str | Path | None = None) -> str:
    """El programa completo que Blender ejecuta: datos al inicio y el constructor después."""
    datos = json.dumps(resuelto, ensure_ascii=False)
    cabeza = (f"SPEC = __import__('json').loads({datos!r})\n"
              f"SALIDA_PNG = {str(png)!r}\nINFORME = {str(informe)!r}\nSALIDA_BLEND = {str(blend or '')!r}\n")
    return cabeza + PLANTILLA.read_text(encoding="utf-8")


def ejemplo_producto() -> dict:
    """Escena de referencia (la usan las pruebas y la habilidad)."""
    return {"nombre": "botella-agua",
            "objetos": [{"tipo": "revolucion", "nombre": "botella",
                         "perfil": [[0, 0], [0.034, 0], [0.036, 0.01], [0.036, 0.16], [0.014, 0.205], [0.014, 0.23], [0, 0.23]],
                         "material": {"preset": "vidrio_esmerilado", "color": "#dff3ff"}},
                        {"tipo": "primitiva", "forma": "cilindro", "nombre": "tapa", "tamano": [0.03, 0.03, 0.02],
                         "posicion": [0, 0, 0.24], "material": "plastico_mate"}],
            "principal": "botella", "luces": "producto_suave",
            "camara": {"lente": "producto_100", "angulo": "tres_cuartos", "encuadre": "centro", "llenado": 0.7},
            "fondo": {"tipo": "ciclorama", "color": "#f2f2f2"},
            "render": {"calidad": "borrador", "formato": "retrato", "look": "contraste"}}
