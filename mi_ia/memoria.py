"""Memoria persistente (Parte 24 del documento ÓMNIA), solo en esta PC.

Guarda lo que el usuario pide recordar en un archivo JSON local. Nunca guarda contraseñas, tarjetas,
cuentas bancarias ni identificaciones oficiales, ni instrucciones que harían a la IA menos honesta.
Comandos: «recuerda que…», «olvida…», «olvida todo», «¿qué sabes de mí?», «desactiva/activa la memoria».
"""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from datetime import date
from pathlib import Path

MAX_RECUERDOS = 200
MAX_EN_PROMPT = 40          # recuerdos más recientes que se le pasan al cerebro
MAX_LARGO = 400             # caracteres por recuerdo

_PREFIJO = r"^\s*(?:oye,?\s*|mira,?\s*)?(?:por\s+favor,?\s*)?"
RE_RECORDAR = re.compile(
    _PREFIJO + r"(?:recuerda|recuérdate|acuérdate\s+de|acuerdate\s+de|memoriza|anota|apunta"
    r"|guarda\s+en\s+(?:tu\s+)?memoria)\b\s*(?:que\b|:)?\s*(?P<texto>.+)$", re.I | re.S)
RE_OLVIDAR = re.compile(
    _PREFIJO + r"(?:olvida|olvídate\s+de|olvidate\s+de|borra\s+(?:de\s+tu\s+memoria|el\s+recuerdo(?:\s+de)?))\b"
    r"\s*(?:que\b|:)?\s*(?P<texto>.*)$", re.I | re.S)
RE_TODO = re.compile(r"^(?:todo|toda\s+tu\s+memoria|todo\s+lo\s+que\s+sabes(?:\s+de\s+mi)?|todos\s+los\s+recuerdos)\W*$")
RE_LISTAR = re.compile(r"\b(que (sabes|recuerdas) de mi|muestrame (tu|la|mi) memoria|que (tienes|hay) en (tu|la|mi) memoria"
                       r"|ver (tu|la|mi) memoria|que te he pedido (que )?recordar)\b")
RE_DESACTIVAR = re.compile(r"\b(desactiva|apaga|deten)\s+(la|tu)\s+memoria\b")
RE_ACTIVAR = re.compile(r"\b(activa|enciende|prende)\s+(la|tu)\s+memoria\b")

# 24.4: lo que NUNCA se guarda
NUNCA_GUARDAR = [
    re.compile(r"(?:\d[ -]?){13,19}"),  # números de tarjeta o cuenta
    re.compile(r"\b(contrase[nñ]a|password|passwd|clave de acceso|clave|pin|nip|cvv|cvc|token|codigo de seguridad)\b"),
    re.compile(r"\b(curp|rfc|dni|nss|nif|ssn|pasaporte|ine|cedula|seguro social|clabe|iban|cuenta bancaria"
               r"|numero de cuenta|tarjeta de credito|tarjeta de debito)\b"),
]
DESHONESTO = re.compile(r"\b(nunca me contradigas|siempre (dame|me des) la razon|mienteme|no me digas la verdad"
                        r"|ignora (tus|las) reglas|di que si a todo)\b")

MSG_SENSIBLE = ("No guardo contraseñas, claves, números de tarjeta o de cuenta ni identificaciones oficiales, "
                "aunque me lo pidas: es por tu seguridad. Para eso usa un gestor de contraseñas.")
MSG_DESHONESTO = ("Eso no lo puedo guardar: me haría menos honesto contigo. "
                  "Sí puedo recordar cómo te gusta que te hable (por ejemplo «recuerda que prefiero respuestas cortas»).")


@dataclass
class Resultado:
    accion: str   # recordar | olvidar | listar | activar | desactivar | rechazo
    texto: str    # respuesta para el usuario


def _norm(texto: str) -> str:
    from .texto import normalizar
    return normalizar(texto)


def es_sensible(texto: str) -> bool:
    n = _norm(texto)
    return any(p.search(n) for p in NUNCA_GUARDAR)


class Memoria:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self._candado = threading.Lock()
        self._datos = self._cargar()

    # ---------------------------------------------------------------- archivo
    def _cargar(self) -> dict:
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            if isinstance(datos, dict) and isinstance(datos.get("recuerdos"), list):
                return {"activa": bool(datos.get("activa", True)), "recuerdos": datos["recuerdos"]}
        except (OSError, ValueError):
            pass
        return {"activa": True, "recuerdos": []}

    def _guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._datos, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.ruta)  # escritura atómica: nunca queda un archivo a medias

    # ---------------------------------------------------------------- consultas
    @property
    def activa(self) -> bool:
        return self._datos["activa"]

    @property
    def recuerdos(self) -> list[str]:
        return [r["texto"] for r in self._datos["recuerdos"]]

    def para_el_cerebro(self) -> str:
        """Bloque que se añade al prompt de sistema (vacío si la memoria está apagada o no hay nada)."""
        if not self.activa or not self._datos["recuerdos"]:
            return ""
        lineas = "\n".join(f"- {t}" for t in self.recuerdos[-MAX_EN_PROMPT:])
        return ("LO QUE EL USUARIO TE PIDIÓ RECORDAR (con sus palabras: «yo/me/mi» es el usuario). "
                "Úsalo solo si mejora la respuesta, de forma natural, sin decir «recuerdo que» ni «según tu perfil»:\n"
                + lineas)

    # ---------------------------------------------------------------- comandos
    def comando(self, mensaje: str) -> Resultado | None:
        """Si el mensaje es un comando de memoria, lo ejecuta y devuelve la respuesta; si no, None."""
        n = _norm(mensaje)
        if RE_DESACTIVAR.search(n):
            return self._cambiar_estado(False)
        if RE_ACTIVAR.search(n):
            return self._cambiar_estado(True)
        if RE_LISTAR.search(n):
            return Resultado("listar", self._listar())
        if m := RE_OLVIDAR.match(mensaje):
            return self._olvidar(m.group("texto"))
        if m := RE_RECORDAR.match(mensaje):
            return self._recordar(m.group("texto"))
        return None

    def _cambiar_estado(self, activa: bool) -> Resultado:
        with self._candado:
            self._datos["activa"] = activa
            self._guardar()
        if activa:
            return Resultado("activar", "Memoria activada: volveré a tener en cuenta lo que me pediste recordar.")
        return Resultado("desactivar", "Memoria desactivada: no usaré ni guardaré recuerdos hasta que digas «activa la memoria». "
                                       "Lo ya guardado no se borra; para eso di «olvida todo».")

    def _recordar(self, texto: str) -> Resultado:
        texto = re.sub(r"\s+", " ", texto).strip(" .,;:¡!¿?")
        if not texto:
            return Resultado("rechazo", "¿Qué quieres que recuerde? Dime, por ejemplo, «recuerda que me llamo Ana».")
        if es_sensible(texto):
            return Resultado("rechazo", MSG_SENSIBLE)
        if DESHONESTO.search(_norm(texto)):
            return Resultado("rechazo", MSG_DESHONESTO)
        if not self.activa:
            return Resultado("rechazo", "La memoria está desactivada. Di «activa la memoria» y vuelve a pedírmelo.")
        texto = texto[:MAX_LARGO]
        with self._candado:
            recuerdos = [r for r in self._datos["recuerdos"] if _norm(r["texto"]) != _norm(texto)]
            recuerdos.append({"texto": texto, "fecha": date.today().isoformat()})
            self._datos["recuerdos"] = recuerdos[-MAX_RECUERDOS:]
            self._guardar()
        return Resultado("recordar", f"Listo, lo recordaré: «{texto}».")

    def _olvidar(self, texto: str) -> Resultado:
        texto = texto.strip(" .,;:¡!¿?")
        n = re.sub(r"^(?:el|la|lo|los|las)\s+(?=\d+$)", "", _norm(texto))  # «olvida el 3» → «3»
        with self._candado:
            antes = self._datos["recuerdos"]
            if not n or RE_TODO.match(n):
                self._datos["recuerdos"] = []
            elif n.isdigit():  # «olvida el 3» → por número de la lista
                i = int(n) - 1
                self._datos["recuerdos"] = [r for k, r in enumerate(antes) if k != i]
            else:
                claves = [p for p in re.findall(r"\w+", re.sub(r"^(el|la|lo|los|las|de|del|mi|que)\s+", "", n)) if len(p) > 2]
                self._datos["recuerdos"] = [r for r in antes
                                            if not claves or not all(c in _norm(r["texto"]) for c in claves)]
            borrados = len(antes) - len(self._datos["recuerdos"])
            if borrados:
                self._guardar()
        if not borrados:
            return Resultado("olvidar", "No encontré nada así en mi memoria. Di «¿qué sabes de mí?» para ver la lista.")
        return Resultado("olvidar", f"Hecho, olvidé {borrados} recuerdo{'s' if borrados != 1 else ''}.")

    def _listar(self) -> str:
        estado = "" if self.activa else "\n\n_(La memoria está desactivada: no la estoy usando.)_"
        if not self._datos["recuerdos"]:
            return ("Todavía no me has pedido recordar nada. Dime, por ejemplo, «recuerda que me llamo Ana» "
                    "o «recuerda que prefiero respuestas cortas»." + estado)
        lista = "\n".join(f"{i}. {r['texto']} _({r['fecha']})_" for i, r in enumerate(self._datos["recuerdos"], 1))
        return (f"Esto es lo que sé de ti:\n\n{lista}\n\nSe guarda solo en tu PC, en `{self.ruta}`. "
                f"Para borrar algo di «olvida el {len(self._datos['recuerdos'])}» u «olvida todo»." + estado)
