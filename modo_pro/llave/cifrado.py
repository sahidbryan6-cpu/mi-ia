"""Cifrado de la caja: AES-256-GCM con la biblioteca `cryptography` (nunca un cifrado hecho a mano).

- La clave son 32 bytes aleatorios (`secrets`), generados una vez en la PC.
- En Windows la clave se guarda protegida con DPAPI (ligada a la cuenta de Windows del usuario): si alguien copia
  el archivo a otra PC, no le sirve. En otros sistemas se guarda con permisos solo para el dueño.
- Respaldo: la clave se puede exportar envuelta con una frase (scrypt + AES-GCM) como texto "MIA-LLAVE-1:…" para
  guardarlo en una USB o en papel. Sin ese respaldo, si la PC se pierde, la caja no se puede abrir.
- Cada archivo cifrado lleva un encabezado, un nonce nuevo de 12 bytes y la etiqueta de autenticación: si alguien
  cambia un solo byte, descifrar falla (no se aceptan datos alterados).
"""
from __future__ import annotations

import base64
import hashlib
import os
import platform
import secrets
from pathlib import Path

ENCABEZADO = b"MIACAJA1"
PREFIJO_RESPALDO = "MIA-LLAVE-1:"


class ErrorCaja(RuntimeError):
    pass


def _aesgcm(clave: bytes):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:   # sin la biblioteca no se cifra nada (mejor que un cifrado casero)
        raise ErrorCaja("Falta la biblioteca 'cryptography'. Instálala con: pip install cryptography") from e
    if len(clave) != 32:
        raise ErrorCaja("La clave debe tener 32 bytes (AES-256).")
    return AESGCM(clave)


def generar_clave() -> bytes:
    return secrets.token_bytes(32)


def huella(clave: bytes) -> str:
    """Identificador corto de la clave (no la revela): sirve para saber si una caja se cifró con esta llave."""
    return hashlib.sha256(b"mi-ia-llave" + clave).hexdigest()[:16]


def cifrar(clave: bytes, datos: bytes, asociado: bytes = b"") -> bytes:
    nonce = secrets.token_bytes(12)
    return ENCABEZADO + nonce + _aesgcm(clave).encrypt(nonce, datos, asociado or None)


def descifrar(clave: bytes, blob: bytes, asociado: bytes = b"") -> bytes:
    if not blob.startswith(ENCABEZADO) or len(blob) < len(ENCABEZADO) + 12 + 16:
        raise ErrorCaja("No es un archivo de la caja de Mi IA (o está incompleto).")
    nonce, cuerpo = blob[len(ENCABEZADO):len(ENCABEZADO) + 12], blob[len(ENCABEZADO) + 12:]
    try:
        return _aesgcm(clave).decrypt(nonce, cuerpo, asociado or None)
    except Exception as e:
        raise ErrorCaja("No se pudo descifrar: la llave no es la correcta o el archivo fue alterado.") from e


# ---------------------------------------------------------------------------- respaldo con frase
def _derivar(frase: str, sal: bytes) -> bytes:
    if len(frase) < 12:
        raise ErrorCaja("La frase del respaldo debe tener al menos 12 caracteres (mejor 4 o 5 palabras).")
    return hashlib.scrypt(frase.encode("utf-8"), salt=sal, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


def exportar_respaldo(clave: bytes, frase: str) -> str:
    sal = secrets.token_bytes(16)
    blob = cifrar(_derivar(frase, sal), clave, b"respaldo-llave")
    return PREFIJO_RESPALDO + base64.urlsafe_b64encode(sal + blob).decode("ascii")


def importar_respaldo(texto: str, frase: str) -> bytes:
    texto = "".join(texto.split())
    if not texto.startswith(PREFIJO_RESPALDO):
        raise ErrorCaja("Ese texto no es un respaldo de llave de Mi IA.")
    crudo = base64.urlsafe_b64decode(texto[len(PREFIJO_RESPALDO):].encode("ascii"))
    try:
        return descifrar(_derivar(frase, crudo[:16]), crudo[16:], b"respaldo-llave")
    except ErrorCaja as e:
        raise ErrorCaja("La frase no es la correcta.") from e


# ---------------------------------------------------------------------------- guardar la clave en la PC
def _dpapi(datos: bytes, proteger: bool) -> bytes:
    """CryptProtectData / CryptUnprotectData de Windows con ctypes (sin dependencias)."""
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    entrada = BLOB(len(datos), ctypes.cast(ctypes.create_string_buffer(datos, len(datos)), ctypes.POINTER(ctypes.c_char)))
    salida = BLOB()
    crypt32 = ctypes.windll.crypt32
    funcion = crypt32.CryptProtectData if proteger else crypt32.CryptUnprotectData
    if not funcion(ctypes.byref(entrada), None, None, None, None, 0x01, ctypes.byref(salida)):
        raise ErrorCaja("Windows no pudo proteger/desproteger la llave (DPAPI).")
    try:
        return ctypes.string_at(salida.pbData, salida.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(salida.pbData)


def guardar_clave(clave: bytes, archivo: str | Path, sistema: str | None = None) -> Path:
    archivo = Path(archivo)
    archivo.parent.mkdir(parents=True, exist_ok=True)
    sistema = sistema or platform.system()
    contenido = b"DPAPI" + _dpapi(clave, True) if sistema == "Windows" else b"CRUDA" + clave
    tmp = archivo.with_suffix(".tmp")
    tmp.write_bytes(contenido)
    if sistema != "Windows":
        os.chmod(tmp, 0o600)
    tmp.replace(archivo)
    return archivo


def cargar_clave(archivo: str | Path) -> bytes:
    contenido = Path(archivo).read_bytes()
    if contenido.startswith(b"DPAPI"):
        return _dpapi(contenido[5:], False)
    if contenido.startswith(b"CRUDA") and len(contenido) == 37:
        return contenido[5:]
    raise ErrorCaja("El archivo de la llave está dañado.")


def cargar_o_crear(archivo: str | Path) -> tuple[bytes, bool]:
    """Devuelve (clave, es_nueva). Si es nueva, el asistente debe pedir al usuario que haga el respaldo."""
    archivo = Path(archivo)
    if archivo.exists():
        return cargar_clave(archivo), False
    clave = generar_clave()
    guardar_clave(clave, archivo)
    return clave, True
