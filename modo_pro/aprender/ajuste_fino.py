"""Ejemplos para el ajuste fino de Qwen: aprobar turnos buenos, limpiarlos de datos privados y exportarlos.

La idea (Parte 76 del prompt): el modelo aprende la forma de trabajar de Mi IA viendo cientos de ejemplos completos
— pedido → herramientas con argumentos correctos → resultados reales → respuesta revisada con su informe —.
Hay dos fuentes:

1. **Turnos aprobados por el usuario.** Cuando una respuesta quedó como debía, el usuario escribe `/aprobar`
   (o `/aprobar <nota>`). Se guarda ese turno completo, con las llamadas a herramientas y sus resultados reales.
2. **Ejemplos sintéticos** (sintetico.py), hechos ejecutando las herramientas de verdad.

Antes de guardar, todo pasa por `limpiar`: se quitan contraseñas, claves, tarjetas, CURP, RFC, correos y teléfonos,
y los nombres que el usuario declare privados se cambian por "Ana" (también en rutas como C:\\Users\\<nombre>).
Nada de esto sale de la PC: el archivo JSONL lo sube el usuario a SU Colab cuando decide entrenar.

El formato de salida es el de chat con herramientas que entienden Unsloth, TRL y la plantilla de Qwen:
{"messages": [{"role": "system"|"user"|"assistant"|"tool", ...}], "tools": [esquemas JSON de las herramientas]}.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..nucleo.privacidad import censurar

SISTEMA_ENTRENAMIENTO = (
    "Eres Mi IA, un asistente experto que trabaja en la computadora del usuario. Respondes en español de México, claro y "
    "directo. Usas las herramientas para leer, calcular, crear y comprobar en lugar de suponer; nunca inventas datos de "
    "archivos que no leíste. Antes de entregar compruebas lo que hiciste y terminas con lo comprobado, lo que supusiste y "
    "lo que no pudiste. Pides permiso antes de acciones que no se pueden deshacer o que salen de la PC, y nunca guardas "
    "contraseñas ni datos de tarjetas.")

NOMBRE_SUSTITUTO = "Ana"
MAX_CARACTERES_HERRAMIENTA = 2500


def limpiar(texto: str, nombres_privados: list[str] | tuple[str, ...] = ()) -> str:
    """Quita datos personales de un texto de entrenamiento."""
    if not texto:
        return texto
    t = censurar(str(texto))
    for nombre in sorted({n.strip() for n in nombres_privados if n and len(n.strip()) >= 3}, key=len, reverse=True):
        t = re.sub(rf"(?i)\b{re.escape(nombre)}\b", NOMBRE_SUSTITUTO, t)
    t = re.sub(r"(?i)([A-Z]:\\Users\\|/home/|/Users/)(?!Ana\b)[^\\/\s\"']+", lambda m: m.group(1) + NOMBRE_SUSTITUTO, t)
    return t


def _limpiar_valor(v, nombres):
    if isinstance(v, str):
        return limpiar(v, nombres)
    if isinstance(v, dict):
        return {k: _limpiar_valor(x, nombres) for k, x in v.items()}
    if isinstance(v, list):
        return [_limpiar_valor(x, nombres) for x in v]
    return v


def ultimo_turno(mensajes: list[dict]) -> list[dict]:
    """Desde el último mensaje del usuario (que no sea una corrección automática del revisor) hasta el final."""
    for i in range(len(mensajes) - 1, -1, -1):
        m = mensajes[i]
        if m.get("role") == "user" and not str(m.get("content", "")).startswith(("Un revisor", "Revisa tu entrega", "Corrige")):
            return mensajes[i:]
    return []


def normalizar_mensajes(mensajes: list[dict], nombres: list[str] | tuple[str, ...] = ()) -> list[dict]:
    """Del formato de Ollama al de entrenamiento: argumentos como objeto, resultados de herramienta recortados y con nombre."""
    salida = []
    pendientes: list[str] = []
    for m in mensajes:
        rol = m.get("role")
        if rol == "assistant":
            nuevo = {"role": "assistant", "content": limpiar(str(m.get("content") or ""), nombres)}
            llamadas = []
            for ll in m.get("tool_calls") or []:
                f = ll.get("function", ll)
                args = f.get("arguments") or {}
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        args = {"texto": args}
                llamadas.append({"type": "function", "function": {"name": f.get("name"), "arguments": _limpiar_valor(args, nombres)}})
            if llamadas:
                nuevo["tool_calls"] = llamadas
                pendientes = [ll["function"]["name"] for ll in llamadas]
            salida.append(nuevo)
        elif rol == "tool":
            contenido = limpiar(str(m.get("content", "")), nombres)
            if len(contenido) > MAX_CARACTERES_HERRAMIENTA:
                contenido = contenido[:MAX_CARACTERES_HERRAMIENTA] + "\n[…recortado]"
            nombre = m.get("name") or m.get("tool_name") or (pendientes.pop(0) if pendientes else "herramienta")
            salida.append({"role": "tool", "name": nombre, "content": contenido})
        elif rol in ("user", "system"):
            salida.append({"role": rol, "content": limpiar(str(m.get("content", "")), nombres)})
    return salida


def problemas_del_ejemplo(mensajes: list[dict]) -> list[str]:
    """Un ejemplo malo enseña cosas malas: se rechaza antes de guardarlo."""
    p = []
    roles = [m["role"] for m in mensajes]
    if not roles or roles[0] not in ("system", "user"):
        p.append("no empieza con el pedido del usuario")
    if not roles or roles[-1] != "assistant" or not mensajes[-1].get("content", "").strip():
        p.append("no termina con una respuesta del asistente")
    nombres_llamados = [ll["function"]["name"] for m in mensajes for ll in m.get("tool_calls", [])]
    resultados = [m for m in mensajes if m["role"] == "tool"]
    if len(nombres_llamados) != len(resultados):
        p.append(f"hay {len(nombres_llamados)} llamadas y {len(resultados)} resultados de herramienta")
    texto = json.dumps(mensajes, ensure_ascii=False)
    if re.search(r"\[(tarjeta|curp|rfc|contrasena|clave_api) oculto\]", texto) and "no guardo" not in texto.lower():
        p.append("tenía datos secretos (se ocultaron; mejor no usarlo)")
    return p


def herramientas_usadas(mensajes: list[dict]) -> list[str]:
    return list(dict.fromkeys(ll["function"]["name"] for m in mensajes for ll in m.get("tool_calls", [])))


@dataclass
class Aprobados:
    """El archivo de turnos aprobados (.datos/aprendizaje/aprobados.jsonl)."""
    archivo: Path
    nombres_privados: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.archivo = Path(self.archivo)

    def aprobar(self, mensajes: list[dict], nota: str = "", fuente: str = "usuario") -> tuple[bool, str]:
        turno = normalizar_mensajes(ultimo_turno(mensajes), self.nombres_privados)
        problemas = problemas_del_ejemplo(turno)
        if problemas:
            return False, "No guardé el ejemplo: " + "; ".join(problemas) + "."
        registro = {"fecha": dt.datetime.now().isoformat(timespec="seconds"), "fuente": fuente, "nota": limpiar(nota, self.nombres_privados),
                    "herramientas": herramientas_usadas(turno), "mensajes": turno}
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        with self.archivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return True, (f"Guardé este turno como ejemplo de trabajo bien hecho ({len(turno)} mensajes, herramientas: "
                      f"{', '.join(registro['herramientas']) or 'ninguna'}). Llevas {self.contar()} ejemplos aprobados.")

    def leer(self) -> list[dict]:
        if not self.archivo.exists():
            return []
        salida = []
        for linea in self.archivo.read_text(encoding="utf-8").splitlines():
            if linea.strip():
                try:
                    salida.append(json.loads(linea))
                except json.JSONDecodeError:
                    continue
        return salida

    def contar(self) -> int:
        return len(self.leer())


def esquemas_de(nombres: list[str]) -> list[dict]:
    """Esquemas de las herramientas reales de Mi IA (los mismos que ve el modelo cuando trabaja)."""
    import tempfile
    from ..herramientas_ia import Entorno, crear_caja
    caja = crear_caja(Entorno(Path(tempfile.gettempdir())))
    disponibles = set(caja.nombres())
    return caja.esquemas([n for n in nombres if n in disponibles])


def a_entrenamiento(registro: dict, sistema: str = SISTEMA_ENTRENAMIENTO) -> dict:
    mensajes = registro["mensajes"]
    if mensajes and mensajes[0]["role"] != "system":
        mensajes = [{"role": "system", "content": sistema}] + mensajes
    return {"messages": mensajes, "tools": esquemas_de(registro.get("herramientas") or herramientas_usadas(mensajes))}


@dataclass
class InformeExportacion:
    entrenamiento: int
    validacion: int
    repetidos: int
    rechazados: int
    por_herramienta: dict
    archivos: list[str]

    def texto(self) -> str:
        top = ", ".join(f"{k} {v}" for k, v in sorted(self.por_herramienta.items(), key=lambda x: -x[1])[:12])
        return (f"Exporté {self.entrenamiento} ejemplos de entrenamiento y {self.validacion} de validación "
                f"({self.repetidos} repetidos y {self.rechazados} rechazados se quitaron).\nHerramientas: {top or 'ninguna'}.\n"
                f"Archivos: {', '.join(self.archivos)}")


def exportar(registros: list[dict], carpeta: str | Path, validacion: float = 0.1, semilla: int = 7,
             sistema: str = SISTEMA_ENTRENAMIENTO) -> InformeExportacion:
    """Escribe train.jsonl y val.jsonl listos para Colab. Quita repetidos y ejemplos con problemas."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    vistos, buenos, repetidos, rechazados = set(), [], 0, 0
    for r in registros:
        if problemas_del_ejemplo(r["mensajes"]):
            rechazados += 1
            continue
        h = hashlib.sha256(json.dumps(r["mensajes"], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if h in vistos:
            repetidos += 1
            continue
        vistos.add(h)
        buenos.append(a_entrenamiento(r, sistema))
    random.Random(semilla).shuffle(buenos)
    n_val = max(1, round(len(buenos) * validacion)) if len(buenos) >= 10 else 0
    val, ent = buenos[:n_val], buenos[n_val:]
    rutas = []
    for nombre, datos in (("train.jsonl", ent), ("val.jsonl", val)):
        ruta = carpeta / nombre
        ruta.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in datos), encoding="utf-8")
        rutas.append(str(ruta))
    conteo: dict[str, int] = {}
    for d in buenos:
        for n in herramientas_usadas(d["messages"]):
            conteo[n] = conteo.get(n, 0) + 1
    inf = InformeExportacion(len(ent), len(val), repetidos, rechazados, conteo, rutas)
    (carpeta / "resumen.md").write_text("# Conjunto para ajuste fino\n\n" + inf.texto() + "\n", encoding="utf-8")
    return inf
