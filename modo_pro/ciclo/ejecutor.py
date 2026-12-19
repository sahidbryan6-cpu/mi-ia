"""Fase 3: hacer cada paso con herramientas, una acción a la vez.

El modelo no toca la PC directamente: propone UNA acción en JSON (leer, listar, buscar, reemplazar,
crear, comando o terminar) y este módulo la ejecuta con las herramientas, que piden permiso
cuando hace falta. El resultado vuelve al modelo como observación. Así cada cambio es pequeño,
exacto y queda registrado.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ..herramientas.archivos import Archivos
from ..herramientas.comandos import Comandos
from ..nucleo.bitacora import corto
from ..nucleo.llm import ErrorLLM, pedir_json
from .corrector import es_trampa
from .plan import Paso

ACCIONES = ["leer", "listar", "buscar", "reemplazar", "crear", "comando", "terminar"]

ESQUEMA_ACCION = {
    "type": "object",
    "required": ["accion", "motivo"],
    "properties": {
        "accion": {"type": "string", "enum": ACCIONES},
        "motivo": {"type": "string"},
        "ruta": {"type": "string"}, "desde": {"type": "integer"}, "hasta": {"type": "integer"},
        "patron": {"type": "string"}, "expresion": {"type": "string"},
        "viejo": {"type": "string"}, "nuevo": {"type": "string"}, "contenido": {"type": "string"},
        "comando": {"type": "string"}, "resumen": {"type": "string"},
    },
}

PROMPT_EJECUTOR = """Eres el ejecutor del modo profesional de Mi IA. Haces UN paso del plan con acciones pequeñas.
Acciones (responde SOLO un JSON por turno):
- {"accion":"leer","ruta":"a.py","desde":1,"hasta":80,"motivo":"..."}
- {"accion":"listar","ruta":".","patron":"*.py","motivo":"..."}
- {"accion":"buscar","expresion":"def suma","patron":"*.py","motivo":"..."}
- {"accion":"reemplazar","ruta":"a.py","viejo":"texto EXACTO que aparece una sola vez","nuevo":"texto nuevo","motivo":"..."}
- {"accion":"crear","ruta":"nuevo.py","contenido":"...","motivo":"..."}   (solo archivos que no existen)
- {"accion":"comando","comando":"python -m pytest -q","motivo":"..."}
- {"accion":"terminar","resumen":"qué hiciste en este paso","motivo":"..."}
Reglas: lee antes de editar; copia el texto viejo EXACTO de lo que leíste (sin los números de línea);
cambios mínimos; respeta el estilo del proyecto; no toques nada fuera del paso; nunca escondas errores."""


@dataclass
class ResultadoPaso:
    paso_id: int
    terminado: bool = False
    resumen: str = ""
    acciones: list[dict] = field(default_factory=list)
    observaciones: list[str] = field(default_factory=list)
    cambios: list[str] = field(default_factory=list)
    error: str = ""


class Ejecutor:
    def __init__(self, cliente, modelo: str, archivos: Archivos, comandos: Comandos, raiz: str | Path,
                 max_acciones: int = 8, nota=lambda _: None, num_ctx: int = 8192, evento=lambda tipo, **datos: None):
        self.cliente = cliente
        self.modelo = modelo
        self.archivos = archivos
        self.comandos = comandos
        self.raiz = Path(raiz)
        self.max_acciones = max_acciones
        self.nota = nota
        self.num_ctx = num_ctx
        self.evento = evento

    def _ruta(self, r: str) -> Path:
        p = Path(r)
        return p if p.is_absolute() else self.raiz / p

    def accion(self, a: dict) -> tuple[str, bool]:
        """Ejecuta una acción y devuelve (observación, terminó)."""
        tipo = a.get("accion")
        if tipo == "terminar":
            return f"Paso terminado: {a.get('resumen', '')}", True
        if tipo == "leer":
            r = self.archivos.leer(self._ruta(a.get("ruta", "")), a.get("desde", 1) or 1, a.get("hasta"))
            return (r.mensaje + "\n" + r.datos.get("texto", "")) if r.ok else "ERROR: " + r.mensaje, False
        if tipo == "listar":
            r = self.archivos.listar(self._ruta(a.get("ruta", ".") or "."), a.get("patron", "*") or "*")
            return (r.mensaje + "\n" + "\n".join(r.datos.get("archivos", [])[:200])) if r.ok else "ERROR: " + r.mensaje, False
        if tipo == "buscar":
            r = self.archivos.buscar(self.raiz, a.get("expresion", ""), a.get("patron", "*") or "*")
            if not r.ok:
                return "ERROR: " + r.mensaje, False
            return r.mensaje + "\n" + "\n".join(f"{c['archivo']}:{c['linea']}: {c['texto']}" for c in r.datos["coincidencias"][:60]), False
        if tipo == "reemplazar":
            ruta = self._ruta(a.get("ruta", ""))
            viejo, nuevo = a.get("viejo", ""), a.get("nuevo", "")
            motivo = es_trampa(nuevo, viejo)
            if motivo:
                return f"RECHAZADO: el cambio {motivo}. Arregla la causa real.", False
            r = self.archivos.reemplazar_exacto(ruta, viejo, nuevo)
            return (r.mensaje + "\n" + r.datos.get("diff", "")[:2000]) if r.ok else "ERROR: " + r.mensaje, False
        if tipo == "crear":
            contenido = a.get("contenido", "")
            motivo = es_trampa(contenido)
            if motivo:
                return f"RECHAZADO: el archivo {motivo}.", False
            r = self.archivos.crear(self._ruta(a.get("ruta", "")), contenido)
            return r.mensaje if r.ok else "ERROR: " + r.mensaje, False
        if tipo == "comando":
            r = self.comandos.ejecutar(a.get("comando", ""), cwd=self.raiz, segundos=300)
            return r.resumen(2500), False
        return f"ERROR: acción desconocida {tipo}", False

    def ejecutar(self, paso: Paso, contexto: str, instruccion_extra: str = "") -> ResultadoPaso:
        res = ResultadoPaso(paso.id)
        antes = set(self.archivos.cambiados)
        # Atajos deterministas: no gastan llamadas al modelo.
        if paso.tipo == "comando" and paso.comando and not instruccion_extra:
            obs, _ = self.accion({"accion": "comando", "comando": paso.comando})
            res.acciones.append({"accion": "comando", "comando": paso.comando})
            res.observaciones.append(obs)
            res.terminado, res.resumen = True, f"Ejecuté {paso.comando}"
            return res
        if paso.tipo == "leer" and paso.archivos and all(self._ruta(x).is_file() for x in paso.archivos) and not instruccion_extra:
            for x in paso.archivos:
                obs, _ = self.accion({"accion": "leer", "ruta": x})
                res.observaciones.append(obs)
                res.acciones.append({"accion": "leer", "ruta": x})
            res.terminado, res.resumen = True, "Leí " + ", ".join(paso.archivos)
            return res
        if paso.tipo == "verificar":
            res.terminado, res.resumen = True, "Paso de verificación: lo resuelve el verificador"
            return res
        mensajes_base = [{"role": "system", "content": PROMPT_EJECUTOR}]
        tarea = (f"PASO {paso.id}: {paso.descripcion}\nTipo: {paso.tipo}\nArchivos: {', '.join(paso.archivos) or '-'}\n"
                 f"Comando sugerido: {paso.comando or '-'}\nSe comprobará con: {paso.verificacion}\n\n"
                 f"CONTEXTO:\n{contexto[:7000]}")
        if instruccion_extra:
            tarea += f"\n\nCORRECCIÓN NECESARIA:\n{instruccion_extra}"
        for n in range(self.max_acciones):
            historia = "\n\n".join(res.observaciones)[-6000:]
            mensajes = mensajes_base + [{"role": "user", "content": tarea + (f"\n\nOBSERVACIONES HASTA AHORA:\n{historia}" if historia else "")
                                         + f"\n\nAcción {n + 1} de máximo {self.max_acciones}. ¿Siguiente acción?"}]
            try:
                a = pedir_json(self.cliente, self.modelo, mensajes, ESQUEMA_ACCION, num_ctx=self.num_ctx)
            except ErrorLLM as e:
                res.error = str(e)
                break
            self.nota(f"  · {a.get('accion')}: {corto(a.get('motivo', ''), 100)}")
            obs, fin = self.accion(a)
            self.evento("accion", accion=a.get("accion"), ruta=a.get("ruta") or a.get("comando") or "",
                        error=str(obs).startswith("ERROR"), resultado=corto(str(obs).splitlines()[0] if str(obs).strip() else "", 160))
            res.acciones.append({k: (v[:300] if isinstance(v, str) else v) for k, v in a.items()})
            res.observaciones.append(f"[{a.get('accion')}] {obs}")
            if fin:
                res.terminado, res.resumen = True, a.get("resumen", "")
                break
        else:
            res.error = f"Se alcanzó el máximo de {self.max_acciones} acciones sin terminar el paso."
        res.cambios = [c for c in self.archivos.cambiados if c not in antes]
        return res
