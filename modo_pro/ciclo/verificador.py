"""Fase 4: verificar con evidencia, no con suposiciones.

Niveles, del más fuerte al más débil:
1. Ejecutar: pruebas automáticas o el programa mismo (código de salida y salida reales).
2. Comparar contra una referencia con tolerancia (por ejemplo, motor JS contra PyTorch).
3. Sintaxis: que cada archivo compile o se pueda leer.
4. Revisión crítica del modelo con la lista del área (útil, pero no cuenta como prueba).

Trampa conocida: `node --check archivo.js` devuelve 0 aunque un .js con import/export tenga errores,
porque lo trata como script común. Por eso aquí los módulos se revisan con
`node --input-type=module --check` leyendo el archivo por la entrada estándar.
"""
from __future__ import annotations

import html.parser
import json
import math
import py_compile
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from ..nucleo.llm import ErrorLLM, pedir_json


@dataclass
class Verificacion:
    ok: bool
    tipo: str
    detalle: str
    evidencia: str = ""
    fuerte: bool = True  # False si solo es la opinión del modelo


ESM = re.compile(r"^\s*(import\s[^(]|import\{|export\s)", re.M)


class _ParserHTML(html.parser.HTMLParser):
    VACIAS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "param"}

    def __init__(self) -> None:
        super().__init__()
        self.pila: list[str] = []
        self.errores: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag not in self.VACIAS:
            self.pila.append(tag)

    def handle_endtag(self, tag):
        if tag in self.VACIAS:
            return
        if tag in self.pila:
            while self.pila and self.pila[-1] != tag:
                abierta = self.pila.pop()
                if abierta not in ("p", "li", "td", "tr", "th", "option", "dt", "dd"):
                    self.errores.append(f"<{abierta}> sin cerrar antes de </{tag}> (línea {self.getpos()[0]})")
            self.pila.pop()
        else:
            self.errores.append(f"</{tag}> sin abrir (línea {self.getpos()[0]})")


def sintaxis_archivo(ruta: str | Path, node: str | None = None) -> Verificacion:
    p = Path(ruta)
    if not p.is_file():
        return Verificacion(False, "sintaxis", f"No existe {p}")
    suf = p.suffix.lower()
    try:
        if suf == ".py":
            py_compile.compile(str(p), doraise=True)
            return Verificacion(True, "sintaxis", f"{p.name} compila (py_compile)", "py_compile sin errores")
        if suf == ".json":
            json.loads(p.read_text(encoding="utf-8"))
            return Verificacion(True, "sintaxis", f"{p.name} es JSON válido", "json.loads sin errores")
        if suf in (".js", ".mjs", ".cjs"):
            node = node or shutil.which("node")
            if not node:
                return Verificacion(False, "sintaxis", f"No puedo revisar {p.name}: falta Node.js", fuerte=False)
            texto = p.read_text(encoding="utf-8")
            es_modulo = suf == ".mjs" or (suf == ".js" and ESM.search(texto))
            if es_modulo:
                r = subprocess.run([node, "--input-type=module", "--check"], input=texto, capture_output=True, text=True, timeout=60)
            else:
                r = subprocess.run([node, "--check", str(p)], capture_output=True, text=True, timeout=60)
            if r.returncode == 0:
                return Verificacion(True, "sintaxis", f"{p.name} sin errores de sintaxis (node{' módulo' if es_modulo else ''})",
                                    "node --check código 0")
            return Verificacion(False, "sintaxis", f"{p.name} tiene un error de sintaxis", (r.stderr or r.stdout)[-800:])
        if suf in (".html", ".htm"):
            parser = _ParserHTML()
            parser.feed(p.read_text(encoding="utf-8", errors="replace"))
            parser.close()
            sin_cerrar = [t for t in parser.pila if t not in ("html", "body", "head", "p", "li")]
            errores = parser.errores + [f"<{t}> sin cerrar" for t in sin_cerrar]
            if errores:
                return Verificacion(False, "sintaxis", f"{p.name}: HTML mal formado", "; ".join(errores[:5]))
            return Verificacion(True, "sintaxis", f"{p.name}: etiquetas balanceadas", "parser HTML sin errores")
    except py_compile.PyCompileError as e:
        return Verificacion(False, "sintaxis", f"{p.name} no compila", str(e)[-800:])
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return Verificacion(False, "sintaxis", f"{p.name} no se puede leer", str(e)[:400])
    return Verificacion(True, "sintaxis", f"{p.name}: tipo sin revisión de sintaxis", "", fuerte=False)


def resumen_pruebas(salida: str) -> str:
    """Saca el resumen de pytest o node --test de una salida larga."""
    m = re.search(r"=+ (.*(passed|failed|error).*) =+", salida) or re.search(r"(\d+ (passed|failed)[^\n]*)", salida)
    if m:
        return m.group(1).strip()
    n = re.findall(r"^# (tests|pass|fail) (\d+)", salida, re.M)
    if n:
        return ", ".join(f"{k} {v}" for k, v in n)
    return salida.strip().splitlines()[-1][:200] if salida.strip() else ""


def comparar_numeros(obtenido: list[float], esperado: list[float], tolerancia: float) -> Verificacion:
    if len(obtenido) != len(esperado):
        return Verificacion(False, "referencia", f"Tamaños distintos: {len(obtenido)} vs {len(esperado)}")
    dif = max((abs(a - b) for a, b in zip(obtenido, esperado)), default=0.0)
    if math.isnan(dif):
        return Verificacion(False, "referencia", "Hay valores NaN")
    return Verificacion(dif <= tolerancia, "referencia", f"diferencia máxima {dif:.3g} (tolerancia {tolerancia:g})",
                        f"max|a-b| = {dif:.3g}")


class Verificador:
    def __init__(self, comandos, raiz: str | Path, cliente=None, modelo: str = ""):
        self.comandos = comandos
        self.raiz = Path(raiz)
        self.cliente = cliente
        self.modelo = modelo

    def comprobar(self, especificacion: str, contexto: str = "") -> Verificacion:
        e = especificacion.strip()
        low = e.lower()
        if low.startswith("comando:"):
            cmd = e.split(":", 1)[1].strip()
            if not cmd:
                return Verificacion(False, "comando", "La verificación no dice qué comando correr")
            r = self.comandos.ejecutar(cmd, cwd=self.raiz, segundos=600)
            if not r.permitido:
                return Verificacion(False, "comando", f"No corrí '{cmd}' porque no tengo permiso ({r.motivo}).", fuerte=False)
            resumen = resumen_pruebas(r.salida + "\n" + r.error)
            return Verificacion(r.ok, "comando", f"'{cmd}' terminó con código {r.codigo}",
                                (resumen + "\n" if resumen else "") + r.resumen(1500))
        if low.startswith("existe:"):
            ruta = self.raiz / e.split(":", 1)[1].strip()
            return Verificacion(ruta.exists(), "existe", f"{ruta.name} {'existe' if ruta.exists() else 'NO existe'}",
                                f"Path.exists = {ruta.exists()}")
        if low.startswith("contiene:"):
            cuerpo = e.split(":", 1)[1]
            if "|" not in cuerpo:
                return Verificacion(False, "contiene", "Formato: contiene: ruta | texto")
            ruta, texto = (x.strip() for x in cuerpo.split("|", 1))
            p = self.raiz / ruta
            ok = p.is_file() and texto in p.read_text(encoding="utf-8", errors="replace")
            return Verificacion(ok, "contiene", f"{ruta} {'contiene' if ok else 'NO contiene'} «{texto[:60]}»", f"búsqueda exacta = {ok}")
        if low.startswith("sintaxis:"):
            rutas = [x.strip() for x in e.split(":", 1)[1].split(",") if x.strip()]
            resultados = [sintaxis_archivo(self.raiz / r) for r in rutas]
            ok = all(r.ok for r in resultados)
            return Verificacion(ok, "sintaxis", "; ".join(r.detalle for r in resultados), "\n".join(r.evidencia for r in resultados))
        return self.revision(e, contexto)

    def revision(self, criterio: str, contexto: str) -> Verificacion:
        """Revisión crítica por el modelo. No cuenta como prueba fuerte."""
        if not self.cliente:
            return Verificacion(False, "revision", f"No hay modelo para revisar: «{criterio}»", fuerte=False)
        esquema = {"type": "object", "required": ["cumple", "motivos"],
                   "properties": {"cumple": {"type": "boolean"}, "motivos": {"type": "array", "items": {"type": "string"}}}}
        try:
            d = pedir_json(self.cliente, self.modelo, [
                {"role": "system", "content": "Eres un revisor exigente. Juzga SOLO con la evidencia dada. Si falta evidencia, cumple=false."},
                {"role": "user", "content": f"CRITERIO: {criterio}\n\nEVIDENCIA:\n{contexto[:6000]}\n\nResponde JSON con cumple y motivos."}],
                esquema)
        except ErrorLLM:
            try:
                vivo = bool(self.cliente.disponible())
            except Exception:
                vivo = False
            if not vivo:
                raise  # el ciclo se encarga: guarda el avance y cierra con informe
            return Verificacion(False, "revision", "El modelo no dio una revisión válida; no lo doy por comprobado.", fuerte=False)
        return Verificacion(bool(d["cumple"]), "revision", "; ".join(d["motivos"])[:500], "opinión del modelo", fuerte=False)

    def sintaxis_de(self, rutas: list[str]) -> list[Verificacion]:
        return [sintaxis_archivo(r) for r in rutas if Path(r).suffix.lower() in (".py", ".js", ".mjs", ".cjs", ".json", ".html", ".htm")]

    def correr_pruebas(self, comandos: list[str]) -> list[Verificacion]:
        return [self.comprobar("comando: " + c) for c in comandos]
