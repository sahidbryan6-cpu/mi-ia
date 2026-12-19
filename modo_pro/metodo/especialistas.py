"""Especialistas con contexto limpio.

Un modelo pequeño trabaja mejor con poco texto y una sola tarea. En vez de que el agente principal cargue cinco páginas
web completas (y se le llene el contexto), le pide a un **especialista** que las lea y le devuelva 10 líneas con fuente.
El especialista empieza con un contexto vacío (solo su papel y su tarea), tiene solo las herramientas de su oficio, un
límite de vueltas y un límite de tamaño para lo que entrega. El principal recibe el resultado ya resumido.

Es la misma técnica que usan los equipos profesionales: quien coordina no lee todo; recibe informes cortos de quien sí lo
leyó. Los especialistas no pueden delegar a su vez (no hay cadenas infinitas) y siguen la misma política de permisos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

ROLES: dict[str, dict] = {
    "investigador": {
        "herramientas": ["buscar_web", "leer_pagina", "leer_pdf", "fecha_y_hora", "calcular"],
        "instrucciones": (
            "Eres un investigador. Busca en varias fuentes (al menos 2 cuando se pueda), lee las páginas, y entrega SOLO "
            "hallazgos verificados en viñetas: cada viñeta con el dato, la fuente (título y dirección) y la fecha si la hay. "
            "Si dos fuentes no coinciden, dilo. Si no encontraste algo, dilo. No inventes nada. Máximo 12 viñetas."),
        "maximo": 2400, "vueltas": 8},
    "lector": {
        "herramientas": ["leer_archivo", "leer_pdf", "buscar_en_archivos", "listar_carpeta", "leer_texto_de_imagen"],
        "instrucciones": (
            "Eres un lector cuidadoso. Lee lo necesario de los archivos indicados y entrega un resumen enfocado en la "
            "pregunta: datos exactos, con archivo y línea o página de donde salen. No resumas lo que no se pregunta. "
            "Máximo 15 viñetas."),
        "maximo": 2400, "vueltas": 8},
    "programador": {
        "herramientas": ["leer_archivo", "buscar_en_archivos", "listar_carpeta", "escribir_archivo", "reemplazar_en_archivo",
                         "ejecutar_comando", "ejecutar_python"],
        "instrucciones": (
            "Eres un programador profesional. Haz SOLO la tarea indicada, con el cambio más pequeño que la resuelva. "
            "Lee antes de cambiar. Ejecuta las pruebas o un ejemplo para demostrar que funciona. Entrega: qué archivos "
            "cambiaste, qué hace el cambio y la salida real de la prueba. Si algo falla, di qué y por qué."),
        "maximo": 3000, "vueltas": 12},
    "redactor": {
        "herramientas": ["leer_archivo", "buscar_memoria"],
        "instrucciones": (
            "Eres un redactor profesional en español de México. Escribe SOLO la sección pedida, con el material dado, sin "
            "inventar datos. Párrafos claros, sin relleno, con el tono pedido. Entrega solo el texto de la sección."),
        "maximo": 7000, "vueltas": 3},
    "critico": {
        "herramientas": [],
        "instrucciones": (
            "Eres un crítico exigente e independiente. No hiciste este trabajo. Revisa el texto o plan contra lo pedido y "
            "entrega una lista de problemas concretos (qué, dónde, cómo arreglarlo), del más grave al menos grave. Si no "
            "hay problemas graves, dilo en una línea. Máximo 10 puntos."),
        "maximo": 2400, "vueltas": 1},
    "disenador": {
        "herramientas": ["ver_imagen", "calcular", "catalogo_estudio", "criticar_diseno"],
        "instrucciones": (
            "Eres director de arte. Mira la imagen o la descripción y entrega correcciones concretas de composición, luz, "
            "color, tipografía y jerarquía, con valores (por ejemplo: 'sube la luz principal 30 %', 'margen de 64 px'). "
            "Máximo 8 puntos, del más importante al menos."),
        "maximo": 2000, "vueltas": 3},
}


@dataclass
class ResultadoEspecialista:
    rol: str
    texto: str
    vueltas: int = 0
    herramientas: list[str] = field(default_factory=list)
    recortado: bool = False
    se_detuvo: str = ""

    def para_el_principal(self) -> str:
        pie = f"\n(especialista {self.rol}: {self.vueltas} vuelta(s); usó {', '.join(self.herramientas) or 'ninguna herramienta'}"
        pie += "; resultado recortado" if self.recortado else ""
        pie += f"; se detuvo por {self.se_detuvo}" if self.se_detuvo else ""
        return self.texto + pie + ")"


def _recortar(texto: str, maximo: int) -> tuple[str, bool]:
    if len(texto) <= maximo:
        return texto, False
    corte = texto[:maximo].rsplit("\n", 1)[0]
    return corte + "\n[… el especialista escribió más; se recortó para no llenar el contexto]", True


def delegar(motor, modelo: str, rol: str, tarea: str, caja_completa=None, permitir: Callable | None = None,
            contexto: str = "", al_evento: Callable[[str, dict], None] | None = None,
            cancelar: Callable[[], bool] | None = None) -> ResultadoEspecialista:
    """Corre un especialista con contexto limpio. `caja_completa` es la caja de herramientas de la que se toman solo las
    de su oficio (nunca `delegar`, para que no haya cadenas)."""
    from ..motor.herramientas import CajaHerramientas, agente
    if rol not in ROLES:
        return ResultadoEspecialista(rol, f"ERROR: no existe el especialista '{rol}'. Hay: {', '.join(ROLES)}.")
    papel = ROLES[rol]
    caja = CajaHerramientas()
    if caja_completa is not None:
        for nombre in papel["herramientas"]:
            h = caja_completa.obtener(nombre)
            if h:
                caja.registrar(h)
    ev = al_evento or (lambda tipo, datos: None)
    ev("estado", {"texto": f"Le paso la tarea al especialista {rol}"})
    mensajes = [{"role": "system", "content": papel["instrucciones"] + "\nResponde en español de México."},
                {"role": "user", "content": tarea + (f"\n\nMaterial:\n{contexto}" if contexto else "")}]
    r = agente(motor, modelo, mensajes, caja, permitir, max_vueltas=papel["vueltas"],
               al_evento=lambda t, d: ev(t, {**d, "especialista": rol}) if t == "herramienta" else None, cancelar=cancelar)
    texto, recortado = _recortar((r.texto or "").strip() or "(el especialista no entregó texto)", papel["maximo"])
    return ResultadoEspecialista(rol, texto, r.vueltas, list(dict.fromkeys(u.nombre for u in r.usadas)), recortado, r.se_detuvo)


def roles_para_el_modelo() -> str:
    return "\n".join(f"- {n}: {d['instrucciones'].split('.')[0]}." for n, d in ROLES.items())
