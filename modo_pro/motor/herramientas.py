"""Herramientas nativas: el modelo pide una función, el programa la ejecuta y le regresa el resultado.

Así trabaja un asistente grande: no sabe todo de memoria, usa herramientas (leer, buscar, ejecutar,
calcular) y sigue con lo que encontró. Ollama lo permite con `tools` en /api/chat; el resultado vuelve
como un mensaje de rol "tool" con el nombre de la herramienta.

Piezas:
- `@herramienta`: convierte una función de Python en herramienta, con su esquema JSON sacado de los tipos
  y del docstring (la descripción es lo que el modelo lee para decidir cuándo usarla: debe ser clara).
- `CajaHerramientas`: registro, validación de argumentos, permisos por riesgo y resultados recortados.
- `agente()`: el bucle completo, con protección contra vueltas infinitas y llamadas repetidas.
- Modo de respaldo: si el modelo no tiene herramientas nativas, se le pide la acción como JSON con esquema.
"""
from __future__ import annotations

import inspect
import json
import re
import types
import typing
from dataclasses import dataclass, field
from typing import Any, Callable

from ..nucleo.bitacora import corto
from ..nucleo.permisos import Riesgo
from .ollama import LlamadaHerramienta, Metricas, Respuesta

_TIPOS = {str: "string", int: "integer", float: "number", bool: "boolean", dict: "object"}


def _esquema_de_tipo(t: Any) -> dict:
    origen = typing.get_origin(t)
    if origen in (list, tuple):
        args = typing.get_args(t)
        return {"type": "array", "items": _esquema_de_tipo(args[0]) if args else {}}
    if origen is typing.Union or origen is types.UnionType:      # Optional[X] y también X | None
        no_nulos = [a for a in typing.get_args(t) if a is not type(None)]
        return _esquema_de_tipo(no_nulos[0]) if no_nulos else {"type": "string"}
    if origen is typing.Literal:
        return {"type": "string", "enum": list(typing.get_args(t))}
    return {"type": _TIPOS.get(t, "string")}


def _descripciones(doc: str, parametros: list[str]) -> tuple[str, dict[str, str]]:
    """El primer párrafo del docstring es la descripción; las líneas 'parametro: descripción' (con el nombre
    real de un parámetro) describen cada argumento."""
    parrafos = re.split(r"\n\s*\n", inspect.cleandoc(doc or ""))
    resumen = " ".join(l.strip() for l in parrafos[0].splitlines() if l.strip()) if parrafos else ""
    params: dict[str, str] = {}
    for linea in "\n".join(parrafos[1:]).splitlines():
        m = re.match(r"^\s*(\w+)\s*:\s*(.+)$", linea)
        if m and m.group(1) in parametros:
            params[m.group(1)] = m.group(2).strip()
    return resumen, params


@dataclass
class Herramienta:
    nombre: str
    descripcion: str
    parametros: dict
    funcion: Callable[..., Any]
    riesgo: Riesgo = Riesgo.LECTURA
    permiso_propio: bool = False   # True: la herramienta pide permiso por dentro (Archivos, Comandos); no se pregunta dos veces

    def esquema(self) -> dict:
        return {"type": "function", "function": {"name": self.nombre, "description": self.descripcion, "parameters": self.parametros}}


def herramienta(riesgo: Riesgo = Riesgo.LECTURA, nombre: str | None = None, descripcion: str | None = None,
                permiso_propio: bool = False):
    """Decorador: `@herramienta(Riesgo.ESCRITURA)` sobre una función con tipos y docstring."""
    def envolver(f: Callable[..., Any]) -> Herramienta:
        firma = [p.name for p in inspect.signature(f).parameters.values()]
        resumen, desc_params = _descripciones(f.__doc__ or "", firma)
        hints = typing.get_type_hints(f)
        props, requeridos = {}, []
        for p in inspect.signature(f).parameters.values():
            if p.name.startswith("_"):
                continue
            esquema = _esquema_de_tipo(hints.get(p.name, str))
            if p.name in desc_params:
                esquema["description"] = desc_params[p.name]
            props[p.name] = esquema
            if p.default is inspect.Parameter.empty:
                requeridos.append(p.name)
        return Herramienta(nombre or f.__name__, descripcion or resumen or f.__name__,
                           {"type": "object", "properties": props, "required": requeridos}, f, riesgo, permiso_propio)
    return envolver


@dataclass
class ResultadoHerramienta:
    nombre: str
    ok: bool
    texto: str
    argumentos: dict = field(default_factory=dict)


def _convertir(valor: Any, esquema: dict) -> Any:
    tipo = esquema.get("type")
    try:
        if tipo == "integer" and not isinstance(valor, bool):
            return int(valor)
        if tipo == "number" and not isinstance(valor, bool):
            return float(valor)
        if tipo == "boolean" and isinstance(valor, str):
            return valor.strip().lower() in ("true", "sí", "si", "1", "yes")
        if tipo == "object" and isinstance(valor, str) and valor.strip().startswith("{"):
            return json.loads(valor)          # los modelos pequeños a veces mandan el objeto como texto
        if tipo == "array" and isinstance(valor, str):
            v = json.loads(valor) if valor.strip().startswith("[") else [x.strip() for x in valor.split(",") if x.strip()]
            return v
        if tipo == "string" and not isinstance(valor, str):
            return json.dumps(valor, ensure_ascii=False) if isinstance(valor, (dict, list)) else str(valor)
    except (ValueError, json.JSONDecodeError):
        return valor
    return valor


class CajaHerramientas:
    def __init__(self, max_caracteres: int = 6000):
        self._h: dict[str, Herramienta] = {}
        self.max_caracteres = max_caracteres

    def registrar(self, *hs: Herramienta) -> "CajaHerramientas":
        for h in hs:
            self._h[h.nombre] = h
        return self

    def nombres(self) -> list[str]:
        return list(self._h)

    def obtener(self, nombre: str) -> Herramienta | None:
        return self._h.get(nombre)

    def esquemas(self, nombres: list[str] | None = None) -> list[dict]:
        return [h.esquema() for n, h in self._h.items() if nombres is None or n in nombres]

    def validar(self, h: Herramienta, argumentos: dict) -> tuple[dict, list[str]]:
        props = h.parametros.get("properties", {})
        limpios = {k: _convertir(v, props[k]) for k, v in argumentos.items() if k in props}
        faltan = [r for r in h.parametros.get("required", []) if r not in limpios]
        errores = [f"falta el argumento '{f}'" for f in faltan]
        for k, v in limpios.items():
            enum = props[k].get("enum")
            if enum and v not in enum:
                errores.append(f"'{k}' debe ser uno de {enum}")
        return limpios, errores

    def recortar(self, texto: str) -> str:
        if len(texto) <= self.max_caracteres:
            return texto
        mitad = self.max_caracteres // 2
        return texto[:mitad] + f"\n[… recorté {len(texto) - self.max_caracteres} caracteres del medio …]\n" + texto[-mitad:]

    def ejecutar(self, llamada: LlamadaHerramienta, permitir: Callable[[Herramienta, dict], bool] | None = None) -> ResultadoHerramienta:
        h = self._h.get(llamada.nombre)
        if not h:
            disponibles = ", ".join(self._h) or "ninguna"
            return ResultadoHerramienta(llamada.nombre, False, f"ERROR: no existe la herramienta '{llamada.nombre}'. Disponibles: {disponibles}.")
        args, errores = self.validar(h, llamada.argumentos)
        if errores:
            return ResultadoHerramienta(h.nombre, False, "ERROR: " + "; ".join(errores) + ". Vuelve a pedirla con los argumentos correctos.", args)
        if h.riesgo > Riesgo.LECTURA and not h.permiso_propio and permitir is not None and not permitir(h, args):
            return ResultadoHerramienta(h.nombre, False, "ERROR: el usuario no autorizó esta acción. No insistas; sigue sin ella o explica qué hace falta.", args)
        if h.riesgo == Riesgo.PROHIBIDO:
            return ResultadoHerramienta(h.nombre, False, "ERROR: acción prohibida.", args)
        try:
            salida = h.funcion(**args)
        except Exception as e:  # la herramienta falló: el modelo debe saberlo para cambiar de enfoque
            return ResultadoHerramienta(h.nombre, False, f"ERROR: {type(e).__name__}: {e}", args)
        texto = salida if isinstance(salida, str) else json.dumps(salida, ensure_ascii=False, default=str)
        return ResultadoHerramienta(h.nombre, True, self.recortar(texto), args)


@dataclass
class ResultadoAgente:
    texto: str
    mensajes: list[dict]
    vueltas: int = 0
    usadas: list[ResultadoHerramienta] = field(default_factory=list)
    metricas: Metricas = field(default_factory=Metricas)
    se_detuvo: str = ""   # "", "vueltas", "repetido", "cancelado"


ESQUEMA_ACCION = {
    "type": "object",
    "properties": {
        "accion": {"type": "string", "enum": ["herramienta", "responder"]},
        "nombre": {"type": "string"}, "argumentos": {"type": "object"}, "respuesta": {"type": "string"},
    },
    "required": ["accion"],
}


def _instrucciones_modo_json(caja: CajaHerramientas) -> str:
    lineas = ["Puedes usar herramientas. Responde SIEMPRE con JSON: "
              '{"accion":"herramienta","nombre":"...","argumentos":{...}} para usar una, o '
              '{"accion":"responder","respuesta":"..."} para contestar al usuario. Herramientas:']
    for e in caja.esquemas():
        f = e["function"]
        lineas.append(f"- {f['name']}({', '.join(f['parameters'].get('properties', {}))}): {f['description']}")
    return "\n".join(lineas)


def _sumar(total: Metricas, m: Metricas) -> None:
    total.tokens_entrada += m.tokens_entrada
    total.tokens_cacheados += m.tokens_cacheados
    total.tokens_salida += m.tokens_salida
    total.segundos_total += m.segundos_total
    total.segundos_generando += m.segundos_generando
    total.motivo_fin = m.motivo_fin


def agente(motor, modelo: str, mensajes: list[dict], caja: CajaHerramientas,
           permitir: Callable[[Herramienta, dict], bool] | None = None, max_vueltas: int = 8,
           al_texto: Callable[[str], None] | None = None, al_evento: Callable[[str, dict], None] | None = None,
           pensar: bool | str | None = None, opciones: dict | None = None, nativo: bool | None = None,
           cancelar: Callable[[], bool] | None = None) -> ResultadoAgente:
    """Bucle: el modelo responde o pide herramientas; se ejecutan y se le regresa el resultado, hasta que
    responde sin pedir nada, se acaban las vueltas o repite la misma llamada."""
    evento = al_evento or (lambda tipo, datos: None)
    if nativo is None:
        caps = motor.capacidades(modelo) if hasattr(motor, "capacidades") else None
        nativo = bool(caps and caps.herramientas) or not (caps and caps.conocidas)
    mensajes = list(mensajes)
    if not nativo:
        mensajes.insert(1 if mensajes and mensajes[0].get("role") == "system" else 0,
                        {"role": "system", "content": _instrucciones_modo_json(caja)})
    res = ResultadoAgente("", mensajes)
    vistas: dict[str, int] = {}
    fallos_seguidos: dict[str, int] = {}   # por herramienta: cambiar de estrategia en vez de insistir
    errores_seguidos = 0
    for vuelta in range(1, max_vueltas + 1):
        res.vueltas = vuelta
        if nativo:
            r: Respuesta = motor.conversar(modelo, mensajes, herramientas=caja.esquemas() or None, pensar=pensar,
                                           opciones=opciones, al_texto=al_texto, cancelar=cancelar)
        else:
            r = motor.conversar(modelo, mensajes, formato=ESQUEMA_ACCION, pensar=pensar, opciones=opciones, cancelar=cancelar)
            r = _traducir_json(r, al_texto)
        _sumar(res.metricas, r.metricas)
        if r.cancelada:
            res.texto, res.se_detuvo = r.texto, "cancelado"
            return res
        mensajes.append(r.mensaje_asistente() if nativo else {"role": "assistant", "content": r.texto or json.dumps(
            {"accion": "herramienta", "nombre": r.llamadas[0].nombre, "argumentos": r.llamadas[0].argumentos}, ensure_ascii=False)})
        if not r.llamadas:
            res.texto = r.texto
            return res
        for llamada in sorted(r.llamadas, key=lambda c: c.indice):
            firma = llamada.nombre + json.dumps(llamada.argumentos, sort_keys=True, ensure_ascii=False)
            vistas[firma] = vistas.get(firma, 0) + 1
            if vistas[firma] >= 3:
                res.se_detuvo = "repetido"
                mensajes.append({"role": "user", "content": "Ya pediste esa misma herramienta con los mismos datos varias veces. "
                                 "No la vuelvas a pedir: responde ahora con lo que tienes y di qué faltó."})
                break
            evento("herramienta", {"nombre": llamada.nombre, "argumentos": llamada.argumentos})
            rh = caja.ejecutar(llamada, permitir)
            res.usadas.append(rh)
            evento("resultado", {"nombre": rh.nombre, "ok": rh.ok, "resumen": corto(rh.texto, 160)})
            contenido = rh.texto
            if rh.ok:
                fallos_seguidos[rh.nombre] = 0
                errores_seguidos = 0
            else:
                fallos_seguidos[rh.nombre] = fallos_seguidos.get(rh.nombre, 0) + 1
                errores_seguidos += 1
                if fallos_seguidos[rh.nombre] == 2:
                    contenido += ("\n(Pista: esta herramienta falló dos veces seguidas. No repitas lo mismo: cambia de "
                                  "estrategia — revisa los datos de entrada, lee primero lo que hace falta, usa otra "
                                  "herramienta, o explica al usuario qué falta.)")
                    evento("estrategia", {"texto": f"{rh.nombre} falló dos veces: cambio de estrategia"})
            if nativo:
                mensajes.append({"role": "tool", "tool_name": rh.nombre, "content": contenido})
            else:
                mensajes.append({"role": "user", "content": f"Resultado de {rh.nombre}:\n{contenido}"})
            if errores_seguidos >= 4:
                res.se_detuvo = "errores"
                mensajes.append({"role": "user", "content": "Ya van cuatro errores seguidos. Detente: explica al usuario qué "
                                 "intentaste, qué falló y qué necesitas de él para seguir."})
                break
        if res.se_detuvo in ("repetido", "errores"):
            break
    else:
        res.se_detuvo = "vueltas"
        mensajes.append({"role": "user", "content": "Se acabaron las vueltas de herramientas. Responde ahora con lo que ya "
                                                   "encontraste y di con honestidad qué no alcanzaste a hacer."})
    r = motor.conversar(modelo, mensajes, pensar=pensar, opciones=opciones, al_texto=al_texto, cancelar=cancelar)
    _sumar(res.metricas, r.metricas)
    if not nativo:
        r = _traducir_json(r, None)
    mensajes.append({"role": "assistant", "content": r.texto})
    res.texto = r.texto
    return res


def _traducir_json(r: Respuesta, al_texto: Callable[[str], None] | None) -> Respuesta:
    """En el modo de respaldo el modelo responde JSON; aquí se convierte a texto o a una llamada."""
    from ..nucleo.llm import extraer_json
    try:
        d = extraer_json(r.texto)
    except Exception:
        d = None
    if isinstance(d, dict) and d.get("accion") == "herramienta" and d.get("nombre"):
        return Respuesta(texto="", llamadas=[LlamadaHerramienta(str(d["nombre"]), d.get("argumentos") or {}, 0)],
                         metricas=r.metricas, modelo=r.modelo)
    texto = d.get("respuesta", "") if isinstance(d, dict) and "respuesta" in d else r.texto
    if al_texto and texto:
        al_texto(texto)
    return Respuesta(texto=texto, metricas=r.metricas, modelo=r.modelo)
