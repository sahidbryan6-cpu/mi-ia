"""Memoria de la plática: que la conversación siempre quepa en el contexto del modelo.

Problema: Ollama trae un contexto pequeño por defecto y, cuando la plática no cabe, recorta el principio
sin avisar. Mi IA "olvida" lo que se dijo al inicio.

Solución (la misma idea que usa un asistente grande):
1. Medir: se estima cuántos tokens ocupa todo (instrucciones + resumen + mensajes). La estimación se
   corrige con lo que Ollama reporta de verdad (`prompt_eval_count`).
2. Aplastar primero lo barato: los resultados de herramientas viejos (que pueden ser enormes) se cambian
   por una línea que dice qué fueron.
3. Resumir: si aún no cabe, los mensajes más viejos se convierten en un resumen (decisiones, datos,
   preferencias, archivos tocados, pendientes) y se quitan. El resumen va dentro del mensaje de sistema.
4. Nunca se corta en medio de una herramienta: una respuesta del asistente que pidió herramientas y sus
   resultados se quedan juntos o se van juntos.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..nucleo.bitacora import corto

PROMPT_RESUMEN = """Resume la parte vieja de una conversación entre un usuario y su asistente, para que el asistente
pueda seguir sin perder nada importante. Escribe en español, en viñetas cortas, máximo 220 palabras:
- Lo que el usuario pidió y las decisiones que se tomaron.
- Datos concretos que se mencionaron (nombres de archivos, números, fechas, versiones).
- Preferencias del usuario que se notaron.
- Lo que quedó pendiente.
No inventes nada que no esté en el texto. No incluyas contraseñas, tarjetas ni claves."""


@dataclass
class Conversacion:
    num_ctx: int = 8192
    reserva_respuesta: int = 1500
    umbral: float = 0.75
    conservar: int = 6
    mensajes: list[dict] = field(default_factory=list)
    resumen: str = ""
    caracteres_por_token: float = 3.5
    compactaciones: int = 0

    # ------------------------------------------------------------------ medición
    def tokens(self, texto: str) -> int:
        return int(len(texto) / self.caracteres_por_token) + 1

    def _texto_mensaje(self, m: dict) -> str:
        extra = json.dumps(m.get("tool_calls"), ensure_ascii=False) if m.get("tool_calls") else ""
        return str(m.get("content", "")) + str(m.get("thinking", "")) + extra

    def tokens_totales(self, sistema: str = "") -> int:
        return self.tokens(sistema + self.resumen) + sum(self.tokens(self._texto_mensaje(m)) + 4 for m in self.mensajes)

    def calibrar(self, mensajes_enviados: list[dict], tokens_reales: int) -> None:
        """Ajusta la estimación con lo que Ollama dijo que ocupó el mensaje (prompt_eval_count)."""
        caracteres = sum(len(self._texto_mensaje(m)) for m in mensajes_enviados)
        if tokens_reales > 50 and caracteres > 200:
            nueva = caracteres / tokens_reales
            self.caracteres_por_token = round(0.7 * self.caracteres_por_token + 0.3 * max(1.5, min(6.0, nueva)), 3)

    def limite(self) -> int:
        return int((self.num_ctx - self.reserva_respuesta) * self.umbral)

    def necesita_compactar(self, sistema: str = "") -> bool:
        return self.tokens_totales(sistema) > self.limite()

    # ------------------------------------------------------------------ mensajes
    def agregar(self, mensaje: dict) -> None:
        self.mensajes.append(mensaje)

    def para_modelo(self, sistema: str) -> list[dict]:
        contenido = sistema
        if self.resumen:
            contenido += "\n\n## Resumen de lo que ya se habló (la parte vieja de esta conversación)\n" + self.resumen
        return [{"role": "system", "content": contenido}] + self.mensajes

    # ------------------------------------------------------------------ compactación
    def aplastar_herramientas(self, conservar_ultimos: int = 2, maximo: int = 400) -> int:
        """Cambia resultados de herramientas viejos y largos por una línea. Devuelve cuántos aplastó."""
        indices = [i for i, m in enumerate(self.mensajes) if m.get("role") == "tool"]
        aplastados = 0
        for i in indices[:-conservar_ultimos] if conservar_ultimos else indices:
            m = self.mensajes[i]
            contenido = str(m.get("content", ""))
            if len(contenido) > maximo and not contenido.startswith("[resultado viejo"):
                self.mensajes[i] = dict(m, content=f"[resultado viejo de {m.get('tool_name', 'herramienta')}: "
                                                    f"{len(contenido)} caracteres. Empezaba así: {corto(contenido, 200)}]")
                aplastados += 1
        return aplastados

    def _corte_seguro(self) -> int:
        """Índice desde el que se conservan mensajes: empieza en un mensaje del usuario y no separa herramientas."""
        corte = max(0, len(self.mensajes) - self.conservar)
        while corte < len(self.mensajes) and self.mensajes[corte].get("role") != "user":
            corte += 1
        if corte >= len(self.mensajes):   # no hay un mensaje de usuario reciente: se busca hacia atrás
            corte = max(0, len(self.mensajes) - self.conservar)
            while corte > 0 and self.mensajes[corte].get("role") != "user":
                corte -= 1
        return corte

    def compactar(self, resumir: Callable[[str, str], str], sistema: str = "") -> bool:
        """Deja la conversación dentro del límite. Devuelve True si tuvo que resumir."""
        if not self.necesita_compactar(sistema):
            return False
        self.aplastar_herramientas()
        if not self.necesita_compactar(sistema):
            return False
        corte = self._corte_seguro()
        if corte <= 0:
            self.aplastar_herramientas(conservar_ultimos=0, maximo=200)
            return False
        viejos = self.mensajes[:corte]
        texto = "\n".join(f"{m.get('role')}: {corto(self._texto_mensaje(m), 1200)}" for m in viejos)
        self.resumen = resumir(self.resumen, texto).strip() or self.resumen
        self.mensajes = self.mensajes[corte:]
        self.compactaciones += 1
        return True

    # ------------------------------------------------------------------ guardar
    def guardar(self, archivo: str | Path) -> None:
        Path(archivo).parent.mkdir(parents=True, exist_ok=True)
        datos = {"resumen": self.resumen, "mensajes": self.mensajes, "caracteres_por_token": self.caracteres_por_token,
                 "compactaciones": self.compactaciones}
        Path(archivo).write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def cargar(cls, archivo: str | Path, **kw) -> "Conversacion":
        c = cls(**kw)
        try:
            d = json.loads(Path(archivo).read_text(encoding="utf-8"))
            c.resumen, c.mensajes = d.get("resumen", ""), d.get("mensajes", [])
            c.caracteres_por_token = float(d.get("caracteres_por_token", 3.5))
            c.compactaciones = int(d.get("compactaciones", 0))
        except (OSError, json.JSONDecodeError):
            pass
        return c


def resumidor(motor, modelo: str) -> Callable[[str, str], str]:
    """Resume con el modelo; si el modelo falla, hace un resumen simple para no perder todo."""
    def resumir(previo: str, texto: str) -> str:
        mensajes = [{"role": "system", "content": PROMPT_RESUMEN},
                    {"role": "user", "content": (f"Resumen anterior:\n{previo}\n\n" if previo else "") + f"Conversación a resumir:\n{texto}"}]
        try:
            return motor.conversar(modelo, mensajes, pensar=False if motor.capacidades(modelo).pensar else None,
                                   opciones={"temperature": 0.1}).texto
        except Exception:
            return resumen_simple(previo, texto)
    return resumir


def resumen_simple(previo: str, texto: str) -> str:
    """Sin modelo: conserva las primeras palabras de cada pedido del usuario."""
    pedidos = [corto(l[len("user: "):], 160) for l in texto.splitlines() if l.startswith("user: ")]
    lineas = ([previo] if previo else []) + [f"- El usuario pidió: {p}" for p in pedidos[-12:]]
    return "\n".join(lineas)
