"""Fase 2: dividir el trabajo en pasos que se puedan comprobar, ordenados por dependencias.

Un plan es válido solo si:
- cada paso dice CÓMO se comprobará (campo `verificacion`);
- los ids son únicos y las dependencias existen y no forman ciclos;
- los pasos de editar o crear dicen qué archivos tocan y los de comando dicen el comando;
- no pasa del máximo de pasos.

Formatos de `verificacion` que el verificador sabe comprobar solo:
    "comando: python -m pytest -q"     el comando debe terminar con código 0
    "existe: ruta/archivo"              el archivo debe existir
    "contiene: ruta/archivo | texto"    el archivo debe contener el texto
    "sintaxis: ruta1, ruta2"            los archivos deben compilar o parsear
    cualquier otro texto                lo revisa el modelo como lista de comprobación (más débil)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from ..nucleo.llm import pedir_json

TIPOS = ["leer", "investigar", "editar", "crear", "comando", "redactar", "disenar", "video", "datos", "verificar", "preguntar"]

ESQUEMA_PLAN = {
    "type": "object",
    "required": ["objetivo", "pasos"],
    "properties": {
        "objetivo": {"type": "string", "minLength": 3},
        "supuestos": {"type": "array", "items": {"type": "string"}},
        "preguntas": {"type": "array", "items": {"type": "string"}},
        "riesgos": {"type": "array", "items": {"type": "string"}},
        "pasos": {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object",
                "required": ["id", "descripcion", "tipo", "verificacion"],
                "properties": {
                    "id": {"type": "integer"},
                    "descripcion": {"type": "string", "minLength": 3},
                    "tipo": {"type": "string", "enum": TIPOS},
                    "archivos": {"type": "array", "items": {"type": "string"}},
                    "comando": {"type": "string"},
                    "verificacion": {"type": "string", "minLength": 3},
                    "depende_de": {"type": "array", "items": {"type": "integer"}},
                    "riesgo": {"type": "string", "enum": ["bajo", "medio", "alto"]},
                },
            },
        },
    },
}


@dataclass
class Paso:
    id: int
    descripcion: str
    tipo: str
    verificacion: str
    archivos: list[str] = field(default_factory=list)
    comando: str = ""
    depende_de: list[int] = field(default_factory=list)
    riesgo: str = "bajo"


@dataclass
class Plan:
    objetivo: str
    pasos: list[Paso]
    supuestos: list[str] = field(default_factory=list)
    preguntas: list[str] = field(default_factory=list)
    riesgos: list[str] = field(default_factory=list)
    origen: str = "modelo"

    def a_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def desde_dict(cls, d: dict) -> "Plan":
        pasos = [Paso(**{k: v for k, v in p.items() if k in Paso.__dataclass_fields__}) for p in d.get("pasos", [])]
        return cls(objetivo=d.get("objetivo", ""), pasos=pasos, supuestos=d.get("supuestos", []) or [],
                   preguntas=d.get("preguntas", []) or [], riesgos=d.get("riesgos", []) or [], origen=d.get("origen", "modelo"))


def validar(d: dict, max_pasos: int = 25) -> list[str]:
    errores = []
    pasos = d.get("pasos", [])
    if len(pasos) > max_pasos:
        errores.append(f"El plan tiene {len(pasos)} pasos; el máximo es {max_pasos}. Agrupa pasos.")
    ids = [p.get("id") for p in pasos]
    if len(set(ids)) != len(ids):
        errores.append("Hay ids de paso repetidos.")
    conocidos = set(ids)
    for p in pasos:
        if not str(p.get("verificacion", "")).strip():
            errores.append(f"El paso {p.get('id')} no dice cómo se comprueba.")
        for dep in p.get("depende_de", []) or []:
            if dep not in conocidos:
                errores.append(f"El paso {p.get('id')} depende de {dep}, que no existe.")
            if dep == p.get("id"):
                errores.append(f"El paso {p.get('id')} depende de sí mismo.")
        if p.get("tipo") in ("editar", "crear") and not p.get("archivos"):
            errores.append(f"El paso {p.get('id')} ({p.get('tipo')}) no dice qué archivos toca.")
        if p.get("tipo") == "comando" and not str(p.get("comando", "")).strip():
            errores.append(f"El paso {p.get('id')} es un comando pero no dice cuál.")
    if not errores:
        try:
            ordenar(Plan.desde_dict(d))
        except ValueError as e:
            errores.append(str(e))
    return errores


def ordenar(plan: Plan) -> list[Paso]:
    """Orden topológico estable (Kahn): respeta dependencias y, si no hay, el orden original."""
    por_id = {p.id: p for p in plan.pasos}
    pendientes = {p.id: set(d for d in p.depende_de if d in por_id) for p in plan.pasos}
    orden: list[Paso] = []
    while pendientes:
        listos = [p.id for p in plan.pasos if p.id in pendientes and not pendientes[p.id]]
        if not listos:
            raise ValueError("Las dependencias del plan forman un ciclo: " + ", ".join(map(str, pendientes)))
        for i in listos:
            orden.append(por_id[i])
            del pendientes[i]
            for deps in pendientes.values():
                deps.discard(i)
    return orden


PROMPT_PLAN = """Eres el planificador del modo profesional de Mi IA. Divide el pedido en pasos pequeños y comprobables.
Reglas:
- Primero entender (leer archivos), luego cambiar, luego comprobar. Si hay lógica que probar, escribe la prueba antes del cambio.
- Cada paso tiene "verificacion" concreta. Prefiere: "comando: <cmd>", "existe: <ruta>", "contiene: <ruta> | <texto>", "sintaxis: <rutas>".
- Rutas relativas a la carpeta del proyecto. No inventes archivos que no aparecen en el contexto salvo los que vas a crear.
- Nada de pasos que publiquen, envíen o borren sin que el pedido lo diga; márcalos con riesgo "alto".
- Si falta un dato imprescindible, ponlo en "preguntas" (máximo 3) en vez de suponerlo.
- Máximo {max_pasos} pasos. Responde solo JSON."""


def planear(cliente, modelo: str, pedido: str, contexto: str, lecciones: list[str], lista: list[str],
            max_pasos: int = 25, num_ctx: int = 8192) -> Plan:
    sistema = PROMPT_PLAN.format(max_pasos=max_pasos)
    usuario = (f"PEDIDO:\n{pedido}\n\nCONTEXTO DEL PROYECTO:\n{contexto[:9000]}\n\n"
               + ("LECCIONES DE TAREAS ANTERIORES:\n- " + "\n- ".join(lecciones) + "\n\n" if lecciones else "")
               + "LISTA DE REVISIÓN DE ESTA ÁREA:\n- " + "\n- ".join(lista))
    d = pedir_json(cliente, modelo, [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                   ESQUEMA_PLAN, validar=lambda x: validar(x, max_pasos), num_ctx=num_ctx)
    return Plan.desde_dict(d)


def plan_por_plantilla(area: str, pedido: str, comandos_prueba: list[str] | None = None) -> Plan:
    """Plan de respaldo cuando el modelo no logra un plan válido: genérico pero comprobable."""
    prueba = (comandos_prueba or [""])[0]
    pasos = [Paso(1, "Leer los archivos relacionados con el pedido y las reglas del proyecto", "leer",
                  "Se identificaron los archivos a cambiar")]
    if area == "programacion":
        pasos += [Paso(2, "Escribir o ajustar una prueba que demuestre lo pedido", "editar", "La prueba existe", ["(por decidir)"], depende_de=[1]),
                  Paso(3, "Hacer el cambio mínimo en el código", "editar", f"comando: {prueba}" if prueba else "El cambio compila", ["(por decidir)"], depende_de=[2]),
                  Paso(4, "Revisar seguridad y código de depuración olvidado", "verificar", "Sin hallazgos graves", depende_de=[3])]
    else:
        pasos += [Paso(2, "Hacer el trabajo pedido en pasos pequeños", "redactar" if area == "documentos" else "editar",
                       "El resultado existe y cumple la lista de revisión", ["(por decidir)"], depende_de=[1]),
                  Paso(3, "Revisar con la lista del área", "verificar", "La lista de revisión se cumple", depende_de=[2])]
    return Plan(objetivo=pedido[:200], pasos=pasos, origen="plantilla",
                supuestos=["El modelo no produjo un plan válido; se usó una plantilla genérica."])


def a_texto(plan: Plan) -> str:
    lineas = [f"Objetivo: {plan.objetivo}"]
    for p in ordenar(plan):
        dep = f" (después de {', '.join(map(str, p.depende_de))})" if p.depende_de else ""
        riesgo = " ⚠ riesgo alto" if p.riesgo == "alto" else ""
        lineas.append(f"  {p.id}. [{p.tipo}] {p.descripcion}{dep}{riesgo}\n      comprobación: {p.verificacion}")
    if plan.riesgos:
        lineas.append("Riesgos: " + "; ".join(plan.riesgos))
    if plan.supuestos:
        lineas.append("Supuestos: " + "; ".join(plan.supuestos))
    return "\n".join(lineas)
