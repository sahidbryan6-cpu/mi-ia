"""Herramientas de texto en español, hechas a mano: normalizar, separar palabras y oraciones."""
import re
import unicodedata

# Palabras muy comunes que no ayudan a buscar.
VACIAS = frozenset("""
a al algo algun alguna algunas alguno algunos ante antes aqui asi aun cada como con contra cual cuales
cualquier cuando de del desde donde dos e el ella ellas ellos en entre era eran es esa esas ese eso esos
esta estaba estan estar este esto estos fue fueron ha habia han hasta hay la las le les lo los mas me mi
mis mucho muy nada ni no nos o otra otras otro otros para pero poco por porque que quien quienes se ser
si sido sin sobre son su sus tambien tan tanto te tiene tienen todo todos tu tus u un una unas uno unos
y ya yo dime explica explicame cuentame sabes saber puedes podrias quiero informacion acerca significa
""".split())

_PALABRA = re.compile(r"[a-z0-9ñ]+")
_ORACION = re.compile(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÑ¿¡0-9\"«(])")
# Abreviaturas e iniciales sueltas ("J. R. R. Tolkien", "a. C.") que no terminan una oración.
_ABREVIATURAS = re.compile(r"(?:^|\s)(?:[A-Za-zÁÉÍÓÚÑ]|Sr|Sra|Dr|Dra|etc|aprox|núm|pág|vol|cap|ej|EE|UU|pron|esp|lat|ing|fr|it|al|gr)\.$")


def sin_acentos(texto: str) -> str:
    """Quita acentos pero conserva la ñ."""
    texto = texto.replace("ñ", "\0").replace("Ñ", "\1")
    nfkd = unicodedata.normalize("NFKD", texto)
    limpio = "".join(c for c in nfkd if not unicodedata.combining(c))
    return limpio.replace("\0", "ñ").replace("\1", "Ñ")


def normalizar(texto: str) -> str:
    return sin_acentos(texto.lower())


def raiz(palabra: str) -> str:
    """Singular aproximado para que singular y plural coincidan (casas→casa, luces→luz, papeles→papel)."""
    if len(palabra) <= 4 or palabra.isdigit():
        return palabra
    if palabra.endswith("ces"):
        return palabra[:-3] + "z"
    if palabra.endswith("es") and palabra[-3] in "lrndj":
        return palabra[:-2]
    if palabra.endswith("s") and not palabra.endswith(("is", "us")):
        return palabra[:-1]
    return palabra


def palabras(texto: str) -> list[str]:
    """Palabras normalizadas, en orden, incluidas las vacías."""
    return _PALABRA.findall(normalizar(texto))


def terminos(texto: str) -> list[str]:
    """Términos para el buscador: sin palabras vacías y reducidos a su raíz."""
    return [raiz(p) for p in palabras(texto) if p not in VACIAS and len(p) > 1]


def oraciones(texto: str) -> list[str]:
    """Separa en oraciones sin cortar en abreviaturas como "Dr." o "EE. UU."."""
    trozos = _ORACION.split(texto.strip())
    resultado: list[str] = []
    for trozo in trozos:
        if resultado and _ABREVIATURAS.search(resultado[-1]):
            resultado[-1] += " " + trozo
        else:
            resultado.append(trozo)
    return [o.strip() for o in resultado if o.strip()]
