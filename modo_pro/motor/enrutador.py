"""Quién atiende cada pedido: el modelo correcto para cada tarea, según lo instalado y la RAM libre.

Papeles:
- rapido:   plática corta y respuestas simples (qwen3.5:2b o 4b)
- general:  la mayoría del trabajo (qwen3.5:9b)
- codigo:   programar (qwen3.5:9b o un modelo de código si está instalado)
- vision:   imágenes y capturas (un modelo con capacidad "vision")
- embeddings: memoria y búsqueda por significado (qwen3-embedding:0.6b)
- nube:     tareas difíciles sin datos personales, si el usuario lo permite y queda cuota (GitHub Models)

La elección se explica en una línea (`motivo`) para que la página pueda mostrar "respondió: local / nube".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

from ..nucleo.privacidad import PROHIBIDOS_EN_MEMORIA, detectar

# Tamaño aproximado en RAM de cada modelo en Q4 (GB), para no cargar uno que no cabe.
# Lo que debe quedar libre DESPUÉS de cargar el modelo para Windows y los programas abiertos. Con 0.8 GB,
# en la laptop del usuario el 9B dejaba ~1 GB libre y Ollama respondía con errores 500.
MARGEN_RAM_GB = 1.8
RAM_MODELO = {"0.8b": 1.2, "1.5b": 1.6, "2b": 2.2, "3b": 2.8, "4b": 3.6, "7b": 5.6, "8b": 6.2, "9b": 7.2, "14b": 10.5}

DIFICIL = re.compile(r"\b(demuestra|demostración|analiza a fondo|compara|razona|optimiza|arquitectura|estrategia|"
                     r"por qué falla|depura|investiga a fondo|plan detallado|revisa críticamente|evalúa)\b", re.I)
# Cuentas: un modelo de 2B las plantea mal aunque use calcular (escribió 16*1250 para «el 16% de 1250» y luego
# reportó 2000). Van al modelo general y razonando antes de responder.
CUENTA = re.compile(r"\d\s*%|\d\s*[-+*/×^]\s*\d|\b(cu[aá]nto (es|son|da|queda|sale|cuesta)|calcula\w*|porcentaje|"
                    r"promedio|ra[ií]z|resuelve|ecuaci[oó]n|descuento|iva|inter[eé]s)\b[^\n]*\d", re.I)
# Preguntas de conocimiento: aunque sean cortas no son plática. Un 2B las contesta mal (en la PC del usuario dijo que en
# una subred /26 caben 32 equipos; son 62). El carril rápido queda para saludos, gracias y charla.
CONOCIMIENTO = re.compile(r"\b(expl[ií]ca\w*|por qu[eé]|c[oó]mo (funciona|se|hago|hacer)|qu[eé] (es|son|significa|diferencia)|"
                          r"cu[aá]nt[oa]s|cu[aá]l(es)? (es|son)|diferencia|define|definici[oó]n|ejemplos?|resume\w*|resumen|"
                          r"describe|ens[eé][nñ]a\w*|tarea|examen)\b", re.I)
CODIGO = re.compile(r"\b(código|codigo|función|funcion|clase|python|javascript|html|css|sql|error|bug|programa|script|api|"
                    r"repositorio|commit|test|prueba unitaria)\b", re.I)


@dataclass
class Eleccion:
    papel: str
    modelo: str
    nube: bool = False
    pensar: bool | None = None
    motivo: str = ""


@dataclass
class Enrutador:
    instalados: list[str]
    general: str = "qwen3.5:9b"
    rapido: str = "qwen3.5:2b"
    intermedio: str = ""                  # p. ej. qwen3.5:4b: cuando el general no cabe en la RAM libre, antes que el rápido
    codigo: str = ""
    vision: str = ""
    embeddings: str = "qwen3-embedding:0.6b"
    nube_modelo: str = "openai/gpt-4.1"
    modo_nube: str = "preguntar"          # "nunca" | "preguntar" | "automatico"
    leer_ram: Callable[[], float | None] = lambda: None
    capacidades: Callable[[str], object] | None = None
    nube_disponible: Callable[[], bool] = lambda: False
    notas: list[str] = field(default_factory=list)

    def _hay(self, nombre: str) -> bool:
        return bool(nombre) and (nombre in self.instalados or (":" not in nombre and any(m.split(":")[0] == nombre for m in self.instalados)))

    def _tamano(self, modelo: str) -> float:
        m = re.search(r":(\d+(?:\.\d+)?b)", modelo.lower())
        return RAM_MODELO.get(m.group(1), 6.0) if m else 6.0

    def cabe(self, modelo: str) -> bool:
        ram = self.leer_ram()
        return ram is None or ram >= self._tamano(modelo) + MARGEN_RAM_GB

    def _primero(self, *candidatos: str) -> str:
        for c in candidatos:
            if self._hay(c) and self.cabe(c):
                return c
        instalados = [c for c in candidatos if self._hay(c)]
        if instalados:          # ninguno cabe holgado: el más chico instalado
            return min(instalados, key=self._tamano)
        return self.instalados[0] if self.instalados else self.general

    def modelo_vision(self) -> str:
        if self._hay(self.vision) and (self.cabe(self.vision) or not self._con_vision(self.intermedio)):
            return self.vision
        if self._con_vision(self.intermedio):         # el de visión no cabe en la RAM: el intermedio también ve
            return self.intermedio
        if self._hay(self.vision):
            return self.vision
        if self.capacidades:
            for m in self.instalados:
                caps = self.capacidades(m)
                if getattr(caps, "vision", False):
                    return m
        return ""

    def _con_vision(self, modelo: str) -> bool:
        if not (modelo and self._hay(modelo) and self.capacidades):
            return False
        return bool(getattr(self.capacidades(modelo), "vision", False))

    def elegir(self, pedido: str, imagenes: bool = False, permitir_nube: bool = False, area: str = "", trabajo: bool = False) -> Eleccion:
        """trabajo=True cuando el pedido produce algo (un archivo, código, un análisis, usa una habilidad): entonces no se usa el
        modelo rápido aunque el mensaje sea corto ("hazme el informe en Word" es corto, pero no es una plática)."""
        texto = pedido or ""
        if imagenes:
            mv = self.modelo_vision()
            if mv:
                return Eleccion("vision", mv, pensar=False, motivo=f"hay una imagen: uso {mv}, que puede verla")
            self.notas.append("No hay un modelo con visión instalado; uso OCR para leer el texto de la imagen.")
        dificil = bool(DIFICIL.search(texto)) or len(texto) > 1200
        privado = any(h.tipo in PROHIBIDOS_EN_MEMORIA for h in detectar(texto))
        if dificil and permitir_nube and self.modo_nube != "nunca" and not privado and self.nube_disponible():
            return Eleccion("nube", self.nube_modelo, nube=True, motivo="tarea difícil y sin datos privados: consulto un modelo grande en la nube")
        if area == "programacion" or CODIGO.search(texto):
            m = self._primero(self.codigo, self.general, self.intermedio, self.rapido)
            return Eleccion("codigo", m, pensar=dificil or None, motivo=f"programación: uso {m}")
        cuenta = bool(CUENTA.search(texto))
        conocimiento = bool(CONOCIMIENTO.search(texto))
        corto_y_simple = (len(texto) < 120 and not dificil and not cuenta and not conocimiento and "\n" not in texto
                          and not trabajo)
        if corto_y_simple and self._hay(self.rapido):
            return Eleccion("rapido", self.rapido, pensar=False, motivo=f"mensaje corto: respondo rápido con {self.rapido}")
        m = self._primero(self.general, self.intermedio, self.rapido)
        motivo = f"uso {m}" + (" y razono antes de responder" if dificil or cuenta else "")
        if m != self.general and self._hay(self.general):
            motivo += f" (no hay RAM libre suficiente para {self.general})"
        return Eleccion("general", m, pensar=True if (dificil or cuenta) else False, motivo=motivo)
