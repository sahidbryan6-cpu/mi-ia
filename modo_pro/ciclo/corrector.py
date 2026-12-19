"""Buscar la causa real de un fallo y decidir qué hacer.

Reglas:
- Leer el error y ubicarlo (archivo, línea, tipo) antes de proponer nada.
- Formular una hipótesis de causa y pedir un cambio pequeño que la ataque.
- Si el MISMO fallo se repite, cambiar de estrategia (releer el archivo completo, revisar
  supuestos, buscar dónde se usa); a la tercera, detenerse y reportarlo con honestidad.
- No "tapar" el error: prohibido borrar pruebas, poner try/except vacíos o bajar la tolerancia
  para que pase.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class Diagnostico:
    categoria: str
    archivo: str = ""
    linea: int = 0
    mensaje: str = ""
    pista: str = ""


PISTAS = {
    "sintaxis": "Revisa paréntesis, comillas, dos puntos y sangría alrededor de la línea indicada.",
    "nombre": "Una variable o función no existe con ese nombre: revisa mayúsculas, importaciones y el orden de definición.",
    "importacion": "Falta instalar un paquete o la ruta de importación es incorrecta.",
    "tipo": "Se usó un valor de un tipo distinto al esperado: revisa qué devuelve la función anterior.",
    "prueba": "La prueba falló: compara lo esperado con lo obtenido y decide si el error está en el código o en la prueba.",
    "archivo": "Un archivo no existe o la ruta es relativa a otra carpeta.",
    "permiso": "El sistema no dio permiso: no lo fuerces; pide al usuario o usa otra carpeta.",
    "tiempo": "El programa tardó demasiado: puede haber un bucle infinito o una espera de entrada.",
    "red": "No hubo conexión o el servicio no respondió: reintenta más tarde o usa la copia local.",
    "negado": "El usuario no autorizó la acción, o está prohibida: no insistas ni la rodees; anótala como pendiente y sigue.",
    "desconocido": "Lee el mensaje completo y reproduce el fallo con el caso más pequeño posible.",
}


def diagnosticar(texto: str) -> Diagnostico:
    t = texto or ""
    archivo, linea = "", 0
    m = list(re.finditer(r'File "([^"]+)", line (\d+)', t))
    if m:
        archivo, linea = m[-1].group(1), int(m[-1].group(2))
    else:
        m2 = re.search(r"([\w./\\-]+\.(?:m?js|ts|py)):(\d+)", t)
        if m2:
            archivo, linea = m2.group(1), int(m2.group(2))
    reglas = [
        ("negado", r"no autorizado por el usuario|Acción prohibida por seguridad|carpeta del sistema: no la modifico|"
                   r"lectura de internet está desactivada"),
        ("sintaxis", r"SyntaxError|IndentationError|Unexpected token|Unexpected end of input"),
        ("importacion", r"ModuleNotFoundError|ImportError|Cannot find module|ERR_MODULE_NOT_FOUND"),
        ("nombre", r"NameError|ReferenceError|AttributeError|is not defined|has no attribute"),
        ("tipo", r"TypeError|ValueError|is not a function|Cannot read propert"),
        ("prueba", r"AssertionError|assert |FAILED|failed|AssertionError \[ERR_ASSERTION\]|expected"),
        ("archivo", r"FileNotFoundError|ENOENT|No such file"),
        ("permiso", r"PermissionError|EACCES|EPERM|Acceso denegado|Access is denied"),
        ("tiempo", r"cortado por tiempo|TimeoutExpired|timed out"),
        ("red", r"ConnectionError|URLError|ECONNREFUSED|getaddrinfo|Name or service not known"),
    ]
    categoria = next((c for c, rx in reglas if re.search(rx, t)), "desconocido")
    lineas_error = [l.strip() for l in t.strip().splitlines() if re.search(r"Error|error|FAILED|assert", l)]
    mensaje = (lineas_error[-1] if lineas_error else (t.strip().splitlines() or [""])[-1])[:300]
    return Diagnostico(categoria, archivo, linea, mensaje, PISTAS[categoria])


def firma(texto: str) -> str:
    """Huella del fallo sin números variables, rutas temporales ni tiempos, para detectar repeticiones."""
    d = diagnosticar(texto)
    base = f"{d.categoria}|{Path_nombre(d.archivo)}|{d.mensaje}"
    base = re.sub(r"0x[0-9a-f]+", "#", base)
    base = re.sub(r"\d+(\.\d+)?", "#", base)
    return base.lower()


def Path_nombre(ruta: str) -> str:
    return re.split(r"[\\/]", ruta)[-1] if ruta else ""


TRAMPAS = [
    (r"^\s*except\s*(Exception)?\s*:\s*\n\s*pass", "agrega un except vacío que esconde el error"),
    (r"@pytest\.mark\.skip|it\.skip\(|test\.skip\(", "salta una prueba en vez de arreglar el código"),
    (r"assert\s+True\b", "reemplaza una prueba por assert True"),
]


def es_trampa(nuevo_texto: str, viejo_texto: str = "") -> str:
    """Devuelve el motivo si un cambio intenta esconder el fallo en lugar de arreglarlo."""
    for rx, motivo in TRAMPAS:
        if re.search(rx, nuevo_texto, re.M) and not re.search(rx, viejo_texto, re.M):
            return motivo
    if re.search(r"def test_|test\(|it\(", viejo_texto) and not re.search(r"def test_|test\(|it\(", nuevo_texto):
        return "borra una prueba"
    return ""


class Corrector:
    def __init__(self, max_intentos: int = 3):
        self.max_intentos = max_intentos
        self.historial: dict[int, list[str]] = {}

    def registrar(self, paso_id: int, error: str) -> tuple[str, Diagnostico]:
        """Devuelve la decisión ('reintentar', 'cambiar_estrategia', 'detener') y el diagnóstico."""
        d = diagnosticar(error)
        firmas = self.historial.setdefault(paso_id, [])
        f = firma(error)
        repetido = firmas.count(f)
        firmas.append(f)
        if d.categoria == "negado":
            return "detener", d  # sin permiso no hay nada que corregir: reintentar solo volvería a preguntar
        if len(firmas) >= self.max_intentos:
            return "detener", d
        if repetido >= 1:
            return "cambiar_estrategia", d
        return "reintentar", d

    @staticmethod
    def instruccion(decision: str, d: Diagnostico, error: str) -> str:
        base = (f"La comprobación falló.\nTipo de fallo: {d.categoria}. "
                + (f"Lugar: {d.archivo} línea {d.linea}. " if d.archivo else "")
                + f"Mensaje: {d.mensaje}\nPista: {d.pista}\n"
                "Antes de cambiar nada, di en 'motivo' cuál crees que es la CAUSA REAL. Luego haz el cambio mínimo que la corrige. "
                "Prohibido esconder el fallo (borrar o saltar pruebas, except vacíos, bajar tolerancias).\n"
                f"Salida completa (recortada):\n{error[-2500:]}")
        if decision == "cambiar_estrategia":
            base += ("\n\nEs el MISMO fallo que antes: tu hipótesis anterior era incorrecta. Cambia de estrategia: lee de nuevo "
                     "el archivo completo, busca dónde se usa lo que falla y revisa tus supuestos.")
        return base
