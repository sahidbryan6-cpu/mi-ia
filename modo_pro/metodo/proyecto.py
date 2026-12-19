"""Memoria por proyecto: un archivo MIIA.md en la carpeta de cada proyecto.

Un profesional que retoma un proyecto lee sus notas: qué es, qué reglas tiene, qué se decidió, en qué va y qué falta.
Mi IA hace lo mismo. Al empezar a trabajar en una carpeta con MIIA.md, lo lee (lo que cabe en el presupuesto); al
terminar un trabajo, propone qué agregar (decisiones, estado, pendientes) y lo escribe. El usuario lo puede abrir y
editar en cualquier editor: es Markdown simple.

Reglas: solo se anota lo que pasó en la sesión (nada inventado); los secretos se rechazan con el filtro de privacidad;
las secciones largas se recortan a lo más reciente; antes de escribir se guarda una copia.
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
from pathlib import Path

NOMBRE = "MIIA.md"
SECCIONES = ["Qué es", "Reglas", "Decisiones", "Estado", "Pendientes", "Historial"]
LIMITES = {"Decisiones": 40, "Historial": 30, "Pendientes": 40, "Reglas": 30}
ENCABEZADO = ("# MIIA.md — memoria del proyecto\n\n"
              "> Mi IA lo lee al empezar a trabajar en esta carpeta y lo actualiza al terminar. Puedes editarlo.\n")

ESQUEMA_CAMBIOS = {
    "type": "object",
    "properties": {
        "decisiones": {"type": "array", "items": {"type": "string"}},
        "estado": {"type": "string"},
        "pendientes_nuevos": {"type": "array", "items": {"type": "string"}},
        "pendientes_hechos": {"type": "array", "items": {"type": "string"}},
        "resumen": {"type": "string"},
    },
    "required": ["decisiones", "estado", "pendientes_nuevos", "pendientes_hechos", "resumen"],
}
PROMPT_CAMBIOS = (
    "Actualiza la memoria de un proyecto con lo que pasó en ESTA sesión. Reglas: solo hechos que aparecen en el pedido, "
    "la respuesta o los archivos; nada inventado; frases cortas; 'decisiones' son elecciones que ya se tomaron (tecnología, "
    "formato, nombres); 'estado' es una línea de en qué va el proyecto ahora; 'pendientes_hechos' copia EXACTO el texto de "
    "pendientes de la lista actual que quedaron resueltos; 'resumen' es una línea de lo que se hizo hoy.")


class MemoriaProyecto:
    def __init__(self, carpeta: str | Path):
        self.carpeta = Path(carpeta)
        self.ruta = self.carpeta / NOMBRE

    def existe(self) -> bool:
        return self.ruta.is_file()

    # ------------------------------------------------------------------ leer y escribir
    def leer(self) -> dict[str, list[str]]:
        secciones = {s: [] for s in SECCIONES}
        if not self.existe():
            return secciones
        actual = None
        for linea in self.ruta.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"^##\s+(.+?)\s*$", linea)
            if m:
                actual = next((s for s in SECCIONES if s.lower() == m.group(1).lower()), None)
                if actual is None:            # sección del usuario que no conocemos: se conserva como "Reglas"? no: aparte
                    actual = m.group(1)
                    secciones.setdefault(actual, [])
                continue
            if actual and linea.strip():
                secciones[actual].append(re.sub(r"^\s*[-*]\s+", "", linea).rstrip())
        return secciones

    def escribir(self, secciones: dict[str, list[str]]) -> None:
        if self.existe():
            shutil.copy2(self.ruta, self.ruta.with_name(NOMBRE + ".anterior"))
        partes = [ENCABEZADO]
        for s in list(SECCIONES) + [x for x in secciones if x not in SECCIONES]:
            elementos = secciones.get(s, [])
            if s in LIMITES:
                elementos = elementos[-LIMITES[s]:]
            partes.append(f"\n## {s}\n")
            if s in ("Qué es", "Estado"):
                partes.append("\n".join(elementos) + "\n" if elementos else "")
            else:
                partes.append("".join(f"- {e}\n" for e in elementos))
        self.ruta.write_text("".join(partes), encoding="utf-8")

    def crear(self, descripcion: str, reglas: list[str] | None = None) -> str:
        if self.existe():
            return f"Ya existe {self.ruta}."
        sec = {s: [] for s in SECCIONES}
        sec["Qué es"] = [descripcion.strip()]
        sec["Reglas"] = list(reglas or [])
        sec["Estado"] = ["Recién creado."]
        sec["Historial"] = [f"{dt.date.today().isoformat()}: se creó la memoria del proyecto"]
        self.escribir(sec)
        return f"Creé {self.ruta}: ahí anoto decisiones, estado y pendientes de este proyecto."

    # ------------------------------------------------------------------ para el modelo
    def para_el_modelo(self, presupuesto: int = 2500) -> str:
        if not self.existe():
            return ""
        s = self.leer()
        bloques = [("Qué es", s["Qué es"]), ("Reglas del proyecto (obligatorias)", s["Reglas"]), ("Estado", s["Estado"]),
                   ("Pendientes", s["Pendientes"]), ("Decisiones tomadas (no las cambies sin avisar)", s["Decisiones"][-8:]),
                   ("Lo último que se hizo", s["Historial"][-3:])]
        texto, omitidos = "Memoria de este proyecto (MIIA.md):\n", []
        for titulo, elementos in bloques:
            if not elementos:
                continue
            bloque = f"{titulo}:\n" + "\n".join(f"- {e}" for e in elementos) + "\n"
            if len(texto) + len(bloque) > presupuesto:
                omitidos.append(titulo.split(" (")[0])
                continue
            texto += bloque
        if omitidos:   # una sola línea para lo que no cupo
            texto += f"(No cupieron: {', '.join(omitidos)}. Léelos en MIIA.md si los necesitas.)"
        return texto.strip()

    # ------------------------------------------------------------------ actualizar
    def aplicar(self, cambios: dict, fecha: str | None = None) -> list[str]:
        """Aplica los cambios propuestos. Devuelve lo que se rechazó (secretos)."""
        from ..nucleo.privacidad import puede_guardarse
        fecha = fecha or dt.date.today().isoformat()
        s = self.leer()
        rechazados = []

        def limpio(texto: str) -> bool:
            ok, _ = puede_guardarse(texto)
            if not ok:
                rechazados.append(texto[:40] + "…")
            return ok and bool(texto.strip())

        for d in cambios.get("decisiones", []):
            if limpio(d) and d not in s["Decisiones"]:
                s["Decisiones"].append(f"{fecha}: {d}" if not re.match(r"\d{4}-\d{2}-\d{2}", d) else d)
        hechos = {h.strip().lower() for h in cambios.get("pendientes_hechos", [])}
        s["Pendientes"] = [p for p in s["Pendientes"] if p.strip().lower() not in hechos]
        for p in cambios.get("pendientes_nuevos", []):
            if limpio(p) and p not in s["Pendientes"]:
                s["Pendientes"].append(p)
        if cambios.get("estado") and limpio(cambios["estado"]):
            s["Estado"] = [cambios["estado"].strip()]
        if cambios.get("resumen") and limpio(cambios["resumen"]):
            s["Historial"].append(f"{fecha}: {cambios['resumen'].strip()}")
        self.escribir(s)
        return rechazados

    def proponer(self, motor, modelo: str, pedido: str, respuesta: str, archivos: list[str] | None = None) -> dict:
        from ..nucleo.llm import pedir_json
        actual = self.leer()
        mensajes = [{"role": "system", "content": PROMPT_CAMBIOS},
                    {"role": "user", "content": (f"Pendientes actuales:\n" + "\n".join(f"- {p}" for p in actual["Pendientes"]) +
                                                 f"\n\nPedido:\n{pedido[:2000]}\n\nRespuesta:\n{respuesta[:3000]}\n\nArchivos creados o cambiados: "
                                                 f"{', '.join(Path(a).name for a in (archivos or [])) or 'ninguno'}")}]
        try:
            return pedir_json(motor, modelo, mensajes, ESQUEMA_CAMBIOS, intentos=2)
        except Exception:
            # sin modelo: lo mínimo honesto
            return {"decisiones": [], "estado": "", "pendientes_nuevos": [], "pendientes_hechos": [],
                    "resumen": f"se trabajó en: {pedido.strip()[:90]}"}

    def agregar(self, seccion: str, texto: str) -> str:
        from ..nucleo.privacidad import puede_guardarse
        if seccion not in ("Reglas", "Pendientes", "Decisiones"):
            return "Solo puedo agregar a Reglas, Pendientes o Decisiones."
        ok, motivo = puede_guardarse(texto)
        if not ok:
            return f"No lo anoto: {motivo}"
        s = self.leer()
        s[seccion].append(texto.strip())
        self.escribir(s)
        return f"Anotado en {seccion} de {self.ruta.name}."
