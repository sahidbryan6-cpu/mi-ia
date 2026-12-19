"""Memoria personal: lo que Mi IA sabe de ti entre conversaciones, con reglas claras.

Reglas:
- Solo se guarda lo que tú dijiste. Nada de suposiciones ("le gusta X" porque mencionaste X una vez).
- Nunca se guardan contraseñas, tarjetas, CURP, RFC ni claves (se rechaza aunque lo pidas).
- Temas delicados (salud, religión, política, vida íntima, problemas legales) solo con /recuerda explícito;
  la memoria automática no los propone.
- /memoria muestra todo lo guardado; /olvida borra lo que pidas, por completo.
- Se usan solo los recuerdos que ayudan a la pregunta actual (los 5 más parecidos), más tus preferencias
  de cómo quieres que te responda, que se aplican siempre.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from ..nucleo.privacidad import puede_guardarse

TIPOS = ("preferencia", "proyecto", "materia", "persona", "dato")
DELICADO = re.compile(r"\b(salud|enfermedad|diagn[oó]stico|medicamento|terapia|depresi[oó]n|ansiedad|religi[oó]n|"
                      r"pol[ií]tic[ao]|partido|sexual|embarazo|demanda|denuncia|deuda|sueldo|salario)\b", re.I)

ESQUEMA_PROPUESTA = {"type": "object", "properties": {"hechos": {"type": "array", "items": {"type": "object", "properties": {
    "texto": {"type": "string"}, "tipo": {"type": "string", "enum": list(TIPOS)}}, "required": ["texto", "tipo"]}}},
    "required": ["hechos"]}

PROMPT_PROPUESTA = """Lee la conversación y extrae SOLO hechos duraderos que el USUARIO dijo de sí mismo y que servirán
en otras conversaciones: cómo quiere que le respondan (preferencia), proyectos en los que trabaja (proyecto), materias
que estudia (materia), personas importantes que mencionó (persona) u otros datos estables (dato).
No incluyas lo que dijo el asistente, ni suposiciones, ni cosas de un solo día, ni temas de salud, religión, política
o vida íntima, ni contraseñas o números. Escribe cada hecho en una frase corta, en tercera persona ("Estudia...").
Si no hay nada que valga la pena, devuelve {"hechos": []}."""


@dataclass
class Hecho:
    texto: str
    tipo: str = "dato"
    fuente: str = "usuario"
    fecha: str = field(default_factory=lambda: dt.date.today().isoformat())
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])
    usos: int = 0


def _palabras(t: str) -> set[str]:
    return {w for w in re.findall(r"\w+", t.lower()) if len(w) > 2}


def _parecido(a: str, b: str) -> float:
    pa, pb = _palabras(a), _palabras(b)
    return len(pa & pb) / len(pa | pb) if pa and pb else 0.0


class MemoriaPersonal:
    def __init__(self, archivo: str | Path, embeber: Callable[[list[str]], list[list[float]]] | None = None):
        self.archivo = Path(archivo)
        self.embeber = embeber
        self.hechos: list[Hecho] = []
        self._cargar()

    def _cargar(self) -> None:
        try:
            datos = json.loads(self.archivo.read_text(encoding="utf-8"))
            self.hechos = [Hecho(**h) for h in datos.get("hechos", [])]
        except (OSError, json.JSONDecodeError, TypeError):
            self.hechos = []

    def guardar(self) -> None:
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.archivo.write_text(json.dumps({"hechos": [asdict(h) for h in self.hechos]}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ------------------------------------------------------------------ escribir
    def recordar(self, texto: str, tipo: str = "dato", fuente: str = "usuario", explicito: bool = True) -> tuple[bool, str]:
        texto = " ".join(texto.split())
        if len(texto) < 3:
            return False, "No hay nada que recordar."
        ok, tipos = puede_guardarse(texto)
        if not ok:
            return False, "No guardo eso en la memoria porque trae " + ", ".join(tipos).replace("contrasena", "una contraseña") + "."
        if not explicito and DELICADO.search(texto):
            return False, "Es un tema delicado: solo lo guardo si me lo pides con /recuerda."
        tipo = tipo if tipo in TIPOS else "dato"
        for h in self.hechos:
            if _parecido(h.texto, texto) >= 0.6:
                h.texto, h.tipo, h.fecha = texto, tipo, dt.date.today().isoformat()
                self.guardar()
                return True, f"Actualicé lo que ya sabía: «{texto}»."
        self.hechos.append(Hecho(texto, tipo, fuente))
        self.guardar()
        return True, f"Lo recordaré: «{texto}»."

    def olvidar(self, consulta: str) -> int:
        consulta = consulta.strip()
        antes = len(self.hechos)
        self.hechos = [h for h in self.hechos if not (h.id == consulta or (len(consulta) > 2 and (
            consulta.lower() in h.texto.lower() or _parecido(h.texto, consulta) >= 0.5)))]
        if len(self.hechos) != antes:
            self.guardar()
        return antes - len(self.hechos)

    # ------------------------------------------------------------------ leer
    def preferencias(self) -> list[Hecho]:
        return [h for h in self.hechos if h.tipo == "preferencia"]

    def relevantes(self, consulta: str, k: int = 5) -> list[Hecho]:
        candidatos = [h for h in self.hechos if h.tipo != "preferencia"]
        if not candidatos or not consulta.strip():
            return []
        if self.embeber:
            vecs = self.embeber([consulta] + [h.texto for h in candidatos])
            q = vecs[0]
            puntajes = [sum(a * b for a, b in zip(q, v)) for v in vecs[1:]]
        else:
            puntajes = [_parecido(consulta, h.texto) for h in candidatos]
        orden = sorted(range(len(candidatos)), key=lambda i: -puntajes[i])
        elegidos = [candidatos[i] for i in orden[:k] if puntajes[i] > (0.25 if self.embeber else 0.05)]
        for h in elegidos:
            h.usos += 1
        return elegidos

    def para_el_modelo(self, consulta: str) -> str:
        """Texto corto para el mensaje de sistema: preferencias siempre y lo relevante a la pregunta."""
        partes = []
        if self.preferencias():
            partes.append("Cómo quiere el usuario que le respondas:\n" + "\n".join(f"- {h.texto}" for h in self.preferencias()))
        rel = self.relevantes(consulta)
        if rel:
            partes.append("Datos del usuario que pueden servir para esta pregunta (úsalos solo si cambian la respuesta):\n"
                          + "\n".join(f"- {h.texto}" for h in rel))
        return "\n\n".join(partes)

    def listar(self) -> str:
        if not self.hechos:
            return "No tengo nada guardado de ti todavía."
        grupos: dict[str, list[Hecho]] = {}
        for h in self.hechos:
            grupos.setdefault(h.tipo, []).append(h)
        lineas = []
        for t in TIPOS:
            if t in grupos:
                lineas.append(f"{t.capitalize()}:")
                lineas += [f"  [{h.id}] {h.texto}" for h in grupos[t]]
        return "\n".join(lineas)

    # ------------------------------------------------------------------ automático
    def proponer(self, motor, modelo: str, conversacion: list[dict]) -> list[Hecho]:
        """Pide al modelo hechos candidatos de la conversación. No guarda nada: el asistente decide."""
        from ..nucleo.llm import pedir_json
        texto = "\n".join(f"{m['role']}: {str(m.get('content', ''))[:800]}" for m in conversacion if m.get("role") in ("user", "assistant"))
        try:
            d = pedir_json(motor, modelo, [{"role": "system", "content": PROMPT_PROPUESTA}, {"role": "user", "content": texto[-6000:]}],
                           ESQUEMA_PROPUESTA)
        except Exception:
            return []
        propuestas = []
        for h in d.get("hechos", [])[:5]:
            t = " ".join(str(h.get("texto", "")).split())
            if t and puede_guardarse(t)[0] and not DELICADO.search(t) and not any(_parecido(t, x.texto) >= 0.6 for x in self.hechos):
                propuestas.append(Hecho(t, h.get("tipo", "dato") if h.get("tipo") in TIPOS else "dato", "conversacion"))
        return propuestas
