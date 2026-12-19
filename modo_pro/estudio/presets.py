"""Plantillas profesionales para renders: luces, cámaras, materiales PBR, calidades de render y fondos.

Los valores salen de prácticas de fotografía de producto y de estudio:
- Iluminación de tres puntos (principal, relleno, contorno) con relación de luz principal:relleno de 3:1 a 4:1.
- Cajas de luz grandes y cercanas para sombras suaves en producto; luces duras y lejanas para drama.
- Lentes largos (85–100 mm) para producto y retrato: menos distorsión que un gran angular.
- Materiales con el modelo "Principled BSDF" (metal 0 o 1, rugosidad física, IOR real del vidrio 1.45–1.52, del agua 1.33).
- Manejo de color AgX: no quema los blancos de golpe y da colores más naturales que el estándar.

Todo está en unidades de Blender (metros) y relativo al tamaño del objeto principal, así una plantilla funciona igual
con una lata de 12 cm que con un tenis de 30 cm.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------- luces
# acimut: grados alrededor del objeto, 0 = desde donde mira la cámara, positivo = a la derecha de la cámara
# elevacion: grados sobre el horizonte; distancia: veces el tamaño del objeto; tamano: lado de la luz de área (veces el objeto)
# potencia: relativa (1.0 = principal); temperatura en Kelvin
LUCES: dict[str, dict] = {
    "estudio_tres_puntos": {
        "descripcion": "Clásico de estudio: principal a 45°, relleno suave al otro lado, contorno por detrás para separar del fondo.",
        "luces": [
            {"rol": "principal", "tipo": "AREA", "acimut": 45, "elevacion": 35, "distancia": 2.4, "tamano": 1.2, "potencia": 1.0, "temperatura": 5600},
            {"rol": "relleno", "tipo": "AREA", "acimut": -55, "elevacion": 15, "distancia": 2.8, "tamano": 1.8, "potencia": 0.30, "temperatura": 5600},
            {"rol": "contorno", "tipo": "AREA", "acimut": 165, "elevacion": 45, "distancia": 2.2, "tamano": 0.6, "potencia": 0.8, "temperatura": 6500},
        ],
        "ambiente": 0.05},
    "producto_suave": {
        "descripcion": "Producto en fondo claro: caja de luz grande arriba y dos tiras a los lados; sombras suaves, reflejos limpios.",
        "luces": [
            {"rol": "cenital", "tipo": "AREA", "acimut": 0, "elevacion": 75, "distancia": 2.2, "tamano": 2.5, "potencia": 1.0, "temperatura": 5600},
            {"rol": "tira_izquierda", "tipo": "AREA", "acimut": -80, "elevacion": 20, "distancia": 2.0, "tamano": 1.6, "potencia": 0.45, "forma": "RECTANGLE", "temperatura": 5600},
            {"rol": "tira_derecha", "tipo": "AREA", "acimut": 80, "elevacion": 20, "distancia": 2.0, "tamano": 1.6, "potencia": 0.45, "forma": "RECTANGLE", "temperatura": 5600},
        ],
        "ambiente": 0.25},
    "dramatica": {
        "descripcion": "Luz dura de lado y contorno fuerte, casi sin relleno: para producto premium, bebidas y deportes.",
        "luces": [
            {"rol": "principal", "tipo": "SPOT", "acimut": 80, "elevacion": 25, "distancia": 3.5, "tamano": 0.15, "potencia": 1.0, "temperatura": 4800, "angulo": 35},
            {"rol": "contorno", "tipo": "AREA", "acimut": -150, "elevacion": 30, "distancia": 2.0, "tamano": 0.5, "potencia": 1.2, "temperatura": 7000},
            {"rol": "relleno", "tipo": "AREA", "acimut": -40, "elevacion": 0, "distancia": 3.0, "tamano": 2.0, "potencia": 0.08, "temperatura": 5600},
        ],
        "ambiente": 0.0},
    "joyeria": {
        "descripcion": "Varias tiras de luz para que metales y vidrio tengan reflejos largos y definidos.",
        "luces": [
            {"rol": "tira_1", "tipo": "AREA", "acimut": -60, "elevacion": 30, "distancia": 1.8, "tamano": 1.5, "potencia": 0.7, "forma": "RECTANGLE", "temperatura": 6000},
            {"rol": "tira_2", "tipo": "AREA", "acimut": 60, "elevacion": 30, "distancia": 1.8, "tamano": 1.5, "potencia": 0.7, "forma": "RECTANGLE", "temperatura": 6000},
            {"rol": "cenital", "tipo": "AREA", "acimut": 0, "elevacion": 85, "distancia": 2.0, "tamano": 2.0, "potencia": 1.0, "temperatura": 6000},
            {"rol": "contorno", "tipo": "AREA", "acimut": 180, "elevacion": 20, "distancia": 2.0, "tamano": 1.0, "potencia": 0.6, "temperatura": 6500},
        ],
        "ambiente": 0.1},
    "exterior_dia": {
        "descripcion": "Sol y cielo físico: para arquitectura, autos y objetos al aire libre.",
        "luces": [{"rol": "sol", "tipo": "SUN", "acimut": 35, "elevacion": 40, "potencia": 1.0, "temperatura": 5500, "angulo": 0.6}],
        "cielo": True, "ambiente": 1.0},
    "interior_dia": {
        "descripcion": "Luz de ventana (sol suave) más relleno de rebote: para interiores y espacios.",
        "luces": [
            {"rol": "ventana", "tipo": "AREA", "acimut": 70, "elevacion": 25, "distancia": 2.5, "tamano": 2.5, "potencia": 1.0, "temperatura": 6200},
            {"rol": "rebote", "tipo": "AREA", "acimut": -110, "elevacion": 10, "distancia": 2.5, "tamano": 3.0, "potencia": 0.25, "temperatura": 4500},
        ],
        "ambiente": 0.35},
    "neon": {
        "descripcion": "Dos colores de contorno (magenta y cian) sobre fondo oscuro: gaming, bebidas energéticas, tecnología.",
        "luces": [
            {"rol": "magenta", "tipo": "AREA", "acimut": -110, "elevacion": 15, "distancia": 1.8, "tamano": 1.2, "potencia": 1.0, "color": "#ff2bd6", "forma": "RECTANGLE"},
            {"rol": "cian", "tipo": "AREA", "acimut": 110, "elevacion": 15, "distancia": 1.8, "tamano": 1.2, "potencia": 1.0, "color": "#22d3ee", "forma": "RECTANGLE"},
            {"rol": "frente", "tipo": "AREA", "acimut": 0, "elevacion": 30, "distancia": 3.0, "tamano": 1.5, "potencia": 0.15, "temperatura": 6500},
        ],
        "ambiente": 0.0},
}
POTENCIA_BASE_W = 120.0   # vatios de la luz principal para un objeto de 1 m a distancia 1 m (se escala con la distancia²)

# ---------------------------------------------------------------------------- cámaras
LENTES = {"gran_angular_24": 24, "normal_35": 35, "normal_50": 50, "retrato_85": 85, "producto_100": 100, "tele_135": 135}
ANGULOS = {   # acimut y elevación de la cámara alrededor del objeto (0° = de frente)
    "frente": (0, 5), "tres_cuartos": (35, 18), "perfil": (90, 5), "heroe_bajo": (25, -8), "picado": (20, 45),
    "cenital": (0, 89), "trasero_tres_cuartos": (145, 18)}
ENCUADRES = {"centro": (0.0, 0.0), "tercio_izquierdo": (1 / 6, 0.0), "tercio_derecho": (-1 / 6, 0.0),
             "tercio_inferior": (0.0, 1 / 6), "tercio_superior": (0.0, -1 / 6)}
FORMATOS = {"cuadrado": (1, 1), "horizontal": (16, 9), "vertical": (9, 16), "retrato": (4, 5), "panoramico": (21, 9),
            "carta": (8.5, 11)}

# ---------------------------------------------------------------------------- calidades
CALIDADES = {
    "prueba": {"muestras": 16, "lado_mayor": 320, "ruido": True, "rebotes": 4, "descripcion": "Para probar que la escena se arma (segundos)."},
    "borrador": {"muestras": 48, "lado_mayor": 960, "ruido": True, "rebotes": 6, "descripcion": "Para revisar composición y luz."},
    "revision": {"muestras": 128, "lado_mayor": 1280, "ruido": True, "rebotes": 8, "descripcion": "Para el director de arte."},
    "final": {"muestras": 384, "lado_mayor": 2048, "ruido": True, "rebotes": 12, "descripcion": "Entrega (puede tardar minutos en CPU)."},
}
LOOKS = {"natural": "AgX - Base Contrast", "contraste": "AgX - Medium High Contrast", "intenso": "AgX - Punchy",
         "alto_contraste": "AgX - Very High Contrast", "suave": "AgX - Medium Low Contrast"}

# ---------------------------------------------------------------------------- materiales (Principled BSDF)
# color en hex sRGB; los demás son entradas del nodo Principled de Blender 4/5
MATERIALES: dict[str, dict] = {
    "metal_pulido": {"color": "#d9d9d9", "metallic": 1.0, "roughness": 0.08},
    "metal_cepillado": {"color": "#c8c8c8", "metallic": 1.0, "roughness": 0.32, "anisotropic": 0.6},
    "aluminio_anodizado": {"color": "#3b82f6", "metallic": 1.0, "roughness": 0.35},
    "oro": {"color": "#f5c86a", "metallic": 1.0, "roughness": 0.15},
    "cobre": {"color": "#e0895a", "metallic": 1.0, "roughness": 0.22},
    "cromo": {"color": "#f2f2f2", "metallic": 1.0, "roughness": 0.03},
    "plastico_brillante": {"color": "#e11d48", "roughness": 0.18, "coat": 0.3},
    "plastico_mate": {"color": "#1f2937", "roughness": 0.55},
    "plastico_suave_tacto": {"color": "#111827", "roughness": 0.75, "sheen": 0.2},
    "goma": {"color": "#1a1a1a", "roughness": 0.85},
    "vidrio": {"color": "#ffffff", "roughness": 0.0, "transmission": 1.0, "ior": 1.5},
    "vidrio_ambar": {"color": "#c27b2c", "roughness": 0.02, "transmission": 1.0, "ior": 1.52},
    "vidrio_esmerilado": {"color": "#f3f4f6", "roughness": 0.35, "transmission": 1.0, "ior": 1.5},
    "agua": {"color": "#e0f2fe", "roughness": 0.0, "transmission": 1.0, "ior": 1.33},
    "liquido_color": {"color": "#22c55e", "roughness": 0.05, "transmission": 0.9, "ior": 1.34},
    "ceramica": {"color": "#f8f6f2", "roughness": 0.2, "coat": 0.5},
    "porcelana": {"color": "#ffffff", "roughness": 0.12, "coat": 0.8, "subsurface": 0.05},
    "pintura_auto": {"color": "#b91c1c", "metallic": 0.6, "roughness": 0.35, "coat": 1.0, "coat_roughness": 0.03},
    "tela": {"color": "#64748b", "roughness": 0.9, "sheen": 0.6},
    "malla_deportiva": {"color": "#e5e7eb", "roughness": 0.8, "sheen": 0.4, "procedural": "malla"},
    "cuero": {"color": "#7c4a2d", "roughness": 0.45, "coat": 0.15, "procedural": "cuero"},
    "madera_clara": {"color": "#c89f6d", "roughness": 0.5, "procedural": "madera"},
    "madera_oscura": {"color": "#5b3a24", "roughness": 0.45, "procedural": "madera"},
    "marmol": {"color": "#f1f1f1", "roughness": 0.12, "coat": 0.4, "procedural": "marmol"},
    "concreto": {"color": "#9ca3af", "roughness": 0.85, "procedural": "ruido"},
    "papel": {"color": "#fafaf9", "roughness": 0.9},
    "carton": {"color": "#b08a5a", "roughness": 0.85, "procedural": "ruido"},
    "piel_suave": {"color": "#e8b796", "roughness": 0.45, "subsurface": 0.3},
    "fondo_estudio": {"color": "#f3f4f6", "roughness": 0.6},
    "emisivo": {"color": "#ffffff", "emision": 4.0},
}

FONDOS = {
    "ciclorama": "Fondo infinito curvo (piso y pared sin esquina), color sólido: el clásico de foto de producto.",
    "piso_reflejante": "Piso oscuro con reflejo suave y ambiente negro: producto premium.",
    "transparente": "Sin fondo (PNG con transparencia) y con sombra: para pegar el producto en un diseño.",
    "color": "Solo el color del ambiente, sin piso.",
    "cielo": "Cielo físico (con la plantilla exterior_dia).",
    "hdri": "Imagen HDRI de ambiente (archivo .hdr o .exr, por ejemplo de Poly Haven, licencia CC0).",
}


def kelvin_a_rgb(k: float) -> tuple[float, float, float]:
    """Color de una luz por su temperatura (aproximación de Tanner Helland), en 0..1."""
    import math
    t = max(1000.0, min(40000.0, k)) / 100.0
    if t <= 66:
        r = 255.0
        g = 99.4708025861 * math.log(t) - 161.1195681661
        b = 0.0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307
    else:
        r = 329.698727446 * ((t - 60) ** -0.1332047592)
        g = 288.1221695283 * ((t - 60) ** -0.0755148492)
        b = 255.0
    return tuple(round(max(0.0, min(255.0, c)) / 255.0, 4) for c in (r, g, b))


def hex_a_rgb(h: str) -> tuple[float, float, float]:
    """#rrggbb (sRGB) a lineal 0..1, que es lo que espera Blender en los nodos."""
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(round(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4, 5) for c in srgb)


def catalogo() -> str:
    """Resumen para el modelo: qué plantillas hay (cabe en ~700 tokens)."""
    return ("Luces: " + "; ".join(f"{k} ({v['descripcion'].split(':')[0]})" for k, v in LUCES.items()) +
            "\nLentes: " + ", ".join(LENTES) + "\nÁngulos: " + ", ".join(ANGULOS) + "\nEncuadres: " + ", ".join(ENCUADRES) +
            "\nFormatos: " + ", ".join(FORMATOS) + "\nCalidades: " + ", ".join(CALIDADES) + "\nLooks: " + ", ".join(LOOKS) +
            "\nMateriales: " + ", ".join(MATERIALES) + "\nFondos: " + ", ".join(FONDOS))
