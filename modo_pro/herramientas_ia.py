"""Las herramientas que el modelo puede usar en la conversación normal (no solo en /pro).

Los nombres son fijos: las habilidades (habilidades_es/) los mencionan. Cada herramienta:
- tiene una descripción clara (es lo que el modelo lee para decidir cuándo usarla);
- pide permiso según su riesgo (leer no pregunta; escribir fuera de la carpeta, ejecutar, publicar sí);
- devuelve texto corto y útil, o "ERROR: …" con el motivo, para que el modelo cambie de enfoque.

Para no llenar el contexto de un modelo pequeño, `herramientas_para()` elige solo las que sirven para el pedido.
"""
from __future__ import annotations

import ast
import math
import operator
import re
import shlex
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .nucleo.permisos import Riesgo
from .motor.herramientas import CajaHerramientas, herramienta

BASICAS = ["leer_archivo", "listar_carpeta", "buscar_en_archivos", "calcular", "fecha_y_hora", "buscar_web", "leer_pagina",
           "usar_habilidad", "leer_seccion_habilidad", "recordar", "buscar_memoria"]
OFICINA = ["crear_word", "crear_excel", "crear_presentacion", "revisar_archivo", "ejecutar_python"]
CODIGO = ["escribir_archivo", "reemplazar_en_archivo", "ejecutar_comando", "ejecutar_python"]
LECTURA_EXTRA = ["leer_pdf", "leer_texto_de_imagen", "ver_imagen"]
HABILIDADES = ["leer_archivo_habilidad", "ejecutar_script_habilidad", "listar_habilidades"]


@dataclass
class Entorno:
    """Todo lo que las herramientas necesitan. El asistente lo arma una vez por mensaje."""
    carpeta: Path
    archivos: object = None          # herramientas.archivos.Archivos
    comandos: object = None          # herramientas.comandos.Comandos
    motor: object = None             # motor.ollama.MotorOllama
    modelo_vision: str = ""
    buscador: object = None          # lector_web.Buscador
    leer_url: Callable | None = None
    biblioteca: object = None        # habilidades.cargador.Biblioteca
    memoria: object = None           # memoria.personal.MemoriaPersonal
    apuntes: object = None           # memoria.vectores.AlmacenVectores
    programador: object = None       # programador.Programador
    zona: str = "America/Mexico_City"
    pedido: str = ""
    creados: list[str] = field(default_factory=list)
    evento: Callable[[str, dict], None] = lambda tipo, datos: None
    modelo: str = ""                 # modelo que atiende este mensaje (para especialistas y revisiones)
    plan: object = None              # metodo.plan.Plan del carril proyecto (herramienta marcar_paso)
    delegar: Callable[[str, str], str] | None = None   # especialistas con contexto limpio (herramienta delegar)
    transcriptor: object = None      # faster-whisper ya cargado (o uno de prueba)
    detector: Callable | None = None # detector de caras para reencuadrar video
    modelo_rapido: str = ""          # versión 8: para investigar_a_fondo (resúmenes baratos)
    leer_ram: Callable[[], float | None] | None = None   # para no arrancar tareas pesadas sin RAM libre

    def ruta(self, ruta: str) -> Path:
        p = Path(ruta).expanduser()
        return p if p.is_absolute() else (self.carpeta / p)


# ---------------------------------------------------------------------------- calculadora segura
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
_FUNCS = {"sqrt": math.sqrt, "raiz": math.sqrt, "round": round, "redondear": round, "abs": abs, "min": min, "max": max,
          "sum": lambda *a: sum(a), "log": math.log, "log10": math.log10, "sin": math.sin, "cos": math.cos, "tan": math.tan,
          "ceil": math.ceil, "floor": math.floor}
_CONST = {"pi": math.pi, "e": math.e}


def calcular_seguro(expresion: str) -> float | int:
    """Evalúa aritmética sin `eval`: solo números, operadores y funciones matemáticas conocidas."""
    texto = expresion.replace("×", "*").replace("÷", "/").replace("^", "**")
    texto = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*de\s*", r"(\1/100)*", texto)    # "16% de 450"
    texto = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", texto)
    texto = re.sub(r"(?<=\d),(?=\d{3}\b)", "", texto)                        # 1,234 → 1234

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            if isinstance(n.op, ast.Pow) and abs(ev(n.right)) > 1000:
                raise ValueError("exponente demasiado grande")
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        if isinstance(n, ast.Name) and n.id in _CONST:
            return _CONST[n.id]
        raise ValueError("solo calculo números y operaciones matemáticas")
    return ev(ast.parse(texto, mode="eval"))


def _paginas(texto: str, total: int) -> list[int]:
    if not texto.strip():
        return list(range(1, total + 1))
    salida = set()
    for parte in texto.replace(" ", "").split(","):
        if "-" in parte:
            a, b = parte.split("-", 1)
            salida.update(range(int(a), min(total, int(b)) + 1))
        elif parte:
            salida.add(int(parte))
    return sorted(p for p in salida if 1 <= p <= total)


# ---------------------------------------------------------------------------- herramientas
def crear_caja(e: Entorno) -> CajaHerramientas:
    caja = CajaHerramientas(max_caracteres=6000)

    @herramienta(nombre="leer_archivo")
    def leer_archivo(ruta: str, desde: int = 1, lineas: int = 200) -> str:
        """Lee un archivo de texto o código (con números de línea). Úsala antes de opinar sobre un archivo o cambiarlo.

        ruta: ruta del archivo (relativa a la carpeta de trabajo o absoluta)
        desde: primera línea a leer
        lineas: cuántas líneas leer (máximo 400)
        """
        r = e.archivos.leer(e.ruta(ruta), desde, desde + min(400, max(1, lineas)) - 1)
        return (r.mensaje + "\n" + r.datos.get("texto", "")) if r.ok else "ERROR: " + r.mensaje

    @herramienta(nombre="listar_carpeta")
    def listar_carpeta(ruta: str = ".", patron: str = "*") -> str:
        """Lista los archivos de una carpeta (y subcarpetas) que coinciden con un patrón como *.py.

        ruta: carpeta a listar
        patron: patrón de nombres, por ejemplo *.md
        """
        r = e.archivos.listar(e.ruta(ruta), patron)
        return (r.mensaje + "\n" + "\n".join(r.datos.get("archivos", []))) if r.ok else "ERROR: " + r.mensaje

    @herramienta(nombre="buscar_en_archivos")
    def buscar_en_archivos(texto: str, carpeta: str = ".", patron: str = "*") -> str:
        """Busca un texto en todos los archivos de una carpeta y dice en qué archivo y línea aparece.

        texto: lo que se busca (texto literal)
        carpeta: dónde buscar
        patron: qué archivos revisar, por ejemplo *.py
        """
        r = e.archivos.buscar(e.ruta(carpeta), re.escape(texto), patron)
        lineas = [f"{c['archivo']}:{c['linea']}: {c['texto']}" for c in r.datos.get("coincidencias", [])]
        return (r.mensaje + "\n" + "\n".join(lineas)) if r.ok else "ERROR: " + r.mensaje

    @herramienta(Riesgo.ESCRITURA, nombre="escribir_archivo", permiso_propio=True)
    def escribir_archivo(ruta: str, contenido: str) -> str:
        """Crea un archivo o lo reemplaza completo (deja respaldo del anterior). Para cambiar una parte, usa reemplazar_en_archivo.

        ruta: archivo a escribir
        contenido: el texto completo del archivo
        """
        r = e.archivos.crear(e.ruta(ruta), contenido, sobrescribir=True)
        if r.ok:
            e.creados.append(str(e.ruta(ruta)))
        return r.mensaje if r.ok else "ERROR: " + r.mensaje

    @herramienta(Riesgo.ESCRITURA, nombre="reemplazar_en_archivo", permiso_propio=True)
    def reemplazar_en_archivo(ruta: str, viejo: str, nuevo: str) -> str:
        """Cambia un pedazo exacto de un archivo por otro. 'viejo' debe copiarse tal cual del archivo y aparecer una sola vez.

        ruta: archivo a cambiar
        viejo: texto exacto que se quita
        nuevo: texto que se pone en su lugar
        """
        r = e.archivos.reemplazar_exacto(e.ruta(ruta), viejo, nuevo)
        if r.ok:
            e.creados.append(str(e.ruta(ruta)))
        return r.mensaje if r.ok else "ERROR: " + r.mensaje + " Vuelve a leer el archivo y copia el texto exacto."

    @herramienta(Riesgo.EJECUCION, nombre="ejecutar_comando", permiso_propio=True)
    def ejecutar_comando(comando: str) -> str:
        """Ejecuta un programa en la carpeta de trabajo (pruebas, git status, npm test…). Pide permiso al usuario.

        comando: el comando completo, por ejemplo: python -m pytest -q
        """
        r = e.comandos.ejecutar(comando, cwd=e.carpeta, segundos=180)
        if not getattr(r, "permitido", True):
            return "ERROR: no autorizado por el usuario. " + getattr(r, "motivo", "")
        texto = f"código de salida {r.codigo}\n{(r.salida or '')[-3500:]}"
        if r.error:
            texto += f"\nerrores:\n{r.error[-2000:]}"
        return texto

    @herramienta(Riesgo.EJECUCION, nombre="ejecutar_python", permiso_propio=True)
    def ejecutar_python(codigo: str) -> str:
        """Ejecuta código de Python (para calcular, analizar datos con pandas, hacer gráficas con matplotlib, convertir archivos).
        Imprime con print() lo que necesites ver. Se ejecuta en la carpeta de trabajo.

        codigo: el programa de Python completo
        """
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
            f.write("import matplotlib\nmatplotlib.use('Agg')\n" if "matplotlib" in codigo else "")
            f.write(codigo)
            script = f.name
        try:
            r = e.comandos.ejecutar([sys.executable, script], cwd=e.carpeta, segundos=180)
        finally:
            Path(script).unlink(missing_ok=True)
        if not getattr(r, "permitido", True):
            return "ERROR: no autorizado por el usuario."
        return f"código de salida {r.codigo}\n{(r.salida or '')[-3500:]}" + (f"\nerrores:\n{r.error[-2000:]}" if r.error else "")

    @herramienta(nombre="calcular")
    def calcular(expresion: str) -> str:
        """Calcula una expresión matemática exacta (úsala para CUALQUIER cuenta: no calcules de cabeza).
        Acepta + - * / ** % paréntesis y funciones sqrt, round, abs, min, max, log. Ejemplo: 450*1.16 o 16% de 450.

        expresion: la operación
        """
        v = calcular_seguro(expresion)
        return str(round(v, 10) if isinstance(v, float) else v)

    @herramienta(nombre="fecha_y_hora")
    def fecha_y_hora() -> str:
        """Dice la fecha y la hora actuales del usuario."""
        from .sesion import ahora_local, fecha_en_palabras
        return fecha_en_palabras(ahora_local(e.zona))

    @herramienta(Riesgo.RED, nombre="buscar_web")
    def buscar_web(consulta: str, n: int = 5, fuente: str = "auto") -> str:
        """Busca en internet (gratis) en varias fuentes a la vez. Úsala para datos actuales, documentación, ejemplos de
        código, estudios científicos o manuales. Consultas cortas de 2 a 6 palabras; una búsqueda por idea. Después lee
        las mejores páginas con leer_pagina antes de afirmar algo.

        consulta: lo que se busca (para código y estudios, en inglés suele haber más resultados)
        n: cuántos resultados (máximo 8)
        fuente: auto (elige sola según el tema), general, noticias, codigo (Stack Overflow, GitHub, MDN),
                academico (artículos científicos con DOI), wikipedia o pdf (manuales, libros, leyes)
        """
        from .lector_web import resultados_para_el_modelo
        try:
            res = e.buscador.buscar(consulta, min(8, max(1, n)), fuente=fuente)
        except TypeError:                     # un buscador viejo (o de prueba) sin fuentes especializadas
            res = e.buscador.buscar(consulta, min(8, max(1, n)))
        notas = ("\n(" + " ".join(e.buscador.notas[-2:]) + ")") if not res and getattr(e.buscador, "notas", None) else ""
        return resultados_para_el_modelo(res) + notas

    @herramienta(Riesgo.RED, nombre="leer_pagina")
    def leer_pagina(url: str, buscar: str = "") -> str:
        """Lee una página web (o un PDF en internet) y devuelve su texto limpio. Con 'buscar', solo los fragmentos sobre eso.

        url: dirección completa con https://
        buscar: palabras de lo que necesitas encontrar en la página (opcional)
        """
        from .lector_web import ErrorLectura
        try:
            return (e.leer_url or __import__("modo_pro.lector_web", fromlist=["leer_pagina"]).leer_pagina)(url, buscar=buscar).para_el_modelo()
        except ErrorLectura as err:
            return f"ERROR: {err}"

    @herramienta(nombre="ver_imagen")
    def ver_imagen(ruta: str, pregunta: str = "Describe con detalle lo que ves.") -> str:
        """Mira una imagen, captura de pantalla o página de PDF con el modelo de visión y responde una pregunta sobre ella.

        ruta: archivo de imagen (png, jpg) o PDF
        pregunta: qué quieres saber de la imagen
        """
        from .vision import ver
        return ver(e.motor, e.modelo_vision, e.ruta(ruta), pregunta)

    @herramienta(nombre="leer_pdf")
    def leer_pdf(ruta: str, paginas: str = "") -> str:
        """Lee el texto de un PDF por página. Si una página es escaneada, usa OCR y dice la confianza.

        ruta: archivo PDF
        paginas: páginas a leer, por ejemplo 1-3,5 (vacío = todas)
        """
        from .areas.ocr import ocr_pdf
        r = ocr_pdf(e.ruta(ruta))
        elegidas = set(_paginas(paginas, len(r.paginas)))
        texto = "\n\n".join(f"--- Página {p.numero} ({p.metodo}" + (f", confianza {p.confianza} %" if p.confianza is not None else "")
                            + f") ---\n{p.texto}" for p in r.paginas if p.numero in elegidas)
        avisos = ("\nAvisos: " + "; ".join(r.avisos)) if r.avisos else ""
        return (texto or "(el PDF no tiene texto legible)") + avisos

    @herramienta(nombre="leer_texto_de_imagen")
    def leer_texto_de_imagen(ruta: str) -> str:
        """Saca el texto exacto de una foto o captura (OCR en español e inglés) y dice qué tan confiable es.

        ruta: archivo de imagen
        """
        from PIL import Image
        from .areas.ocr import leer_imagen, mejorar
        with Image.open(e.ruta(ruta)) as im:
            texto, conf = leer_imagen(mejorar(im))
        return f"(confianza {conf if conf is not None else 'desconocida'} %)\n{texto or '(no encontré texto)'}"

    def _oficina(constructor, ruta: str, descripcion: dict, esperado: dict) -> str:
        from .oficina.verificar import revisar
        destino = e.ruta(ruta)
        try:
            constructor(descripcion, destino) if constructor.__name__ == "crear_excel" else constructor(descripcion, destino, e.carpeta)
        except ValueError as err:
            return f"ERROR: {err}"
        e.creados.append(str(destino))
        rev = revisar(destino, esperado, visual=True, carpeta_previas=e.carpeta / ".previas")
        e.evento("archivo", {"ruta": str(destino), "ok": rev.ok, "vista": rev.imagen})
        return rev.resumen() + ("" if rev.ok else " Corrige la descripción y vuelve a crearlo.")

    @herramienta(Riesgo.ESCRITURA, nombre="crear_word")
    def crear_word(ruta: str, descripcion: dict) -> str:
        """Crea un documento de Word (.docx) desde una descripción JSON (titulo, portada, indice, bloques…) y lo revisa.
        El formato exacto está en la habilidad documento-word.

        ruta: dónde guardar, por ejemplo informe.docx
        descripcion: objeto con titulo, autor, portada, indice y bloques
        """
        from .oficina.word import crear_word as construir
        textos = [b.get("texto") for b in descripcion.get("bloques", []) if isinstance(b, dict) and b.get("tipo") == "titulo"][:3]
        return _oficina(construir, ruta, descripcion, {"texto": [t for t in textos if t]})

    @herramienta(Riesgo.ESCRITURA, nombre="crear_excel")
    def crear_excel(ruta: str, descripcion: dict) -> str:
        """Crea una hoja de Excel (.xlsx) con datos, fórmulas, formatos, totales y gráficas, y la recalcula para buscar errores.
        El formato exacto está en la habilidad hoja-excel.

        ruta: dónde guardar, por ejemplo presupuesto.xlsx
        descripcion: objeto con la lista de hojas
        """
        from .oficina.excel import crear_excel as construir
        return _oficina(construir, ruta, descripcion, {"hojas": [str(h.get("nombre", "")) for h in descripcion.get("hojas", []) if h.get("nombre")]})

    @herramienta(Riesgo.ESCRITURA, nombre="crear_presentacion")
    def crear_presentacion(ruta: str, descripcion: dict) -> str:
        """Crea una presentación de PowerPoint (.pptx) con tema de colores, diapositivas y notas, y la revisa.
        El formato exacto está en la habilidad presentacion-powerpoint.

        ruta: dónde guardar, por ejemplo exposicion.pptx
        descripcion: objeto con titulo, tema y diapositivas
        """
        from .oficina.powerpoint import crear_presentacion as construir
        return _oficina(construir, ruta, descripcion, {})

    @herramienta(nombre="revisar_archivo")
    def revisar_archivo(ruta: str, esperado: dict | None = None) -> str:
        """Comprueba un .docx, .xlsx o .pptx: que abra, qué contiene, errores de fórmulas y vista previa.

        ruta: archivo a revisar
        esperado: lo que debe tener, por ejemplo {"texto": ["Conclusiones"], "tablas": 1}
        """
        from .oficina.verificar import revisar
        return revisar(e.ruta(ruta), esperado or {}, carpeta_previas=e.carpeta / ".previas").resumen()

    @herramienta(nombre="usar_habilidad")
    def usar_habilidad(nombre: str) -> str:
        """Carga las instrucciones de una habilidad (receta paso a paso) para hacer bien un tipo de trabajo.

        nombre: nombre de la habilidad, como documento-word o investigacion-profunda
        """
        e.evento("habilidad", {"nombre": nombre, "texto": f"Uso la habilidad {nombre}"})
        return e.biblioteca.instrucciones(nombre, e.pedido)

    @herramienta(nombre="leer_seccion_habilidad")
    def leer_seccion_habilidad(nombre: str, titulo: str) -> str:
        """Lee una sección de una habilidad que no se cargó completa.

        nombre: la habilidad
        titulo: el título de la sección
        """
        return e.biblioteca.seccion(nombre, titulo)

    @herramienta(nombre="leer_archivo_habilidad")
    def leer_archivo_habilidad(nombre: str, ruta: str) -> str:
        """Lee un archivo de una habilidad (referencias, plantillas o el código de un script).

        nombre: la habilidad
        ruta: ruta dentro de la habilidad, por ejemplo references/schemas.md
        """
        return e.biblioteca.leer_archivo(nombre, ruta)

    @herramienta(Riesgo.EJECUCION, nombre="ejecutar_script_habilidad", permiso_propio=True)
    def ejecutar_script_habilidad(nombre: str, script: str, argumentos: str = "") -> str:
        """Ejecuta un script de Python que trae una habilidad (por ejemplo, para recalcular un Excel). Pide permiso.

        nombre: la habilidad
        script: ruta del script dentro de la habilidad, por ejemplo scripts/recalc.py
        argumentos: argumentos del script separados por espacios
        """
        h = e.biblioteca.obtener(nombre)
        if not h:
            return f"ERROR: no existe la habilidad {nombre}."
        destino = (h.carpeta / script).resolve()
        if not str(destino).startswith(str(h.carpeta.resolve())) or destino.suffix != ".py" or not destino.is_file():
            return f"ERROR: {script} no es un script de Python de la habilidad {nombre}."
        r = e.comandos.ejecutar([sys.executable, str(destino), *shlex.split(argumentos, posix=True)], cwd=e.carpeta, segundos=300)
        if not getattr(r, "permitido", True):
            return "ERROR: no autorizado por el usuario."
        return f"código de salida {r.codigo}\n{(r.salida or '')[-3000:]}" + (f"\nerrores:\n{r.error[-1500:]}" if r.error else "")

    @herramienta(nombre="listar_habilidades")
    def listar_habilidades() -> str:
        """Lista todas las habilidades instaladas con lo que hace cada una."""
        return e.biblioteca.catalogo(maximo_caracteres=8000)

    @herramienta(nombre="recordar")
    def recordar(texto: str, tipo: str = "dato") -> str:
        """Guarda en la memoria algo que el USUARIO pidió recordar o dijo de sí mismo (gustos, materias, proyectos,
        cómo quiere las respuestas). Nunca guardes contraseñas ni datos que el usuario no dijo.

        texto: el dato en una frase corta, en tercera persona
        tipo: preferencia, proyecto, materia, persona o dato
        """
        ok, mensaje = e.memoria.recordar(texto, tipo)
        return mensaje if ok else "ERROR: " + mensaje

    @herramienta(nombre="buscar_memoria")
    def buscar_memoria(consulta: str) -> str:
        """Busca en lo que sabes del usuario y en sus apuntes y proyectos indexados.

        consulta: qué buscas
        """
        partes = []
        hechos = e.memoria.relevantes(consulta) if e.memoria else []
        if hechos:
            partes.append("Del usuario:\n" + "\n".join(f"- {h.texto}" for h in hechos))
        if e.apuntes:
            hallados = e.apuntes.buscar(consulta, k=4)
            if hallados:
                partes.append("De sus archivos:\n" + "\n\n".join(f"[{x.cita()}]\n{x.texto[:700]}" for x in hallados))
        return "\n\n".join(partes) or "No encontré nada guardado sobre eso."

    @herramienta(Riesgo.EJECUCION, nombre="programar_tarea", permiso_propio=True)
    def programar_tarea(nombre: str, cuando: str, pedido: str) -> str:
        """Programa una tarea para que Mi IA la haga sola a cierta hora (diario 08:00, semanal lunes 18:30, cada 3 horas,
        una vez 2026-12-20 09:00, al iniciar sesión). Una tarea programada no puede borrar, enviar ni publicar.

        nombre: nombre corto en minúsculas con guiones
        cuando: la programación
        pedido: lo que debe hacer
        """
        if not e.programador:
            return "ERROR: las tareas programadas no están disponibles aquí."
        try:
            return e.programador.crear(nombre, cuando, pedido, str(e.carpeta))[1]
        except ValueError as err:
            return f"ERROR: {err}"

    for h in (leer_archivo, listar_carpeta, buscar_en_archivos, escribir_archivo, reemplazar_en_archivo, ejecutar_comando,
              ejecutar_python, calcular, fecha_y_hora, buscar_web, leer_pagina, ver_imagen, leer_pdf, leer_texto_de_imagen,
              crear_word, crear_excel, crear_presentacion, revisar_archivo, usar_habilidad, leer_seccion_habilidad,
              leer_archivo_habilidad, ejecutar_script_habilidad, listar_habilidades, recordar, buscar_memoria, programar_tarea):
        caja.registrar(h)
    from .herramientas_v7 import registrar_v7      # estudio de diseño, editor de video, plan y especialistas (versión 7)
    return registrar_v7(caja, e)


def herramientas_para(pedido: str, area: str = "", habilidades: list[str] | None = None, hay_imagen: bool = False) -> list[str]:
    """Solo las herramientas que sirven para este pedido (menos tokens y menos confusión para un modelo pequeño)."""
    t = pedido.lower()
    nombres = list(BASICAS)
    hab = set(habilidades or [])
    if area in ("documentos", "datos") or hab & {"documento-word", "hoja-excel", "presentacion-powerpoint", "docx", "xlsx", "pptx",
                                                  "analizar-datos", "tareas-escolares", "redactar-documentos"} \
            or re.search(r"\b(word|docx|excel|xlsx|powerpoint|pptx|presentaci[oó]n|diapositivas|informe|reporte|hoja de c[aá]lculo|gr[aá]fica)\b", t):
        nombres += OFICINA
    if area in ("programacion", "diseno", "sistema", "video") or hab & {"programar-proyecto", "pagina-web", "revisar-diseno", "mcp-builder",
                                                                       "web-artifacts-builder", "frontend-design", "correo-y-github",
                                                                       "diagnostico-pc", "editar-video", "analizar-datos", "crear-habilidad"} \
            or re.search(r"\b(c[oó]digo|programa|script|archivo|carpeta|python|html|css|javascript|prueba|error|crea|escribe|guarda|"
                         r"git|github|commit|push|pull|npm|pip|instala\w*|ejecuta\w*|corre|terminal|consola|comando)\b", t):
        nombres += CODIGO
    if hay_imagen or re.search(r"\b(pdf|imagen|foto|captura|escaneado|escanea|ocr)\b", t) or hab & {"leer-pdf", "ocr-imagenes", "pdf"}:
        nombres += LECTURA_EXTRA
    if hab & {"docx", "xlsx", "pptx", "pdf", "skill-creator", "mcp-builder", "canvas-design", "algorithmic-art", "paint"}:
        nombres += HABILIDADES
    from .herramientas_v7 import ESTUDIO, VIDEO
    if area == "diseno" or hab & {"render-producto", "director-de-arte", "escena-3d-web", "impresion-3d", "cartel-y-marca"} \
            or re.search(r"\b(3d|render\w*|blender|cartel|p[oó]ster|flyer|post|historia|banner|logo|imprimir|impresi[oó]n 3d|stl|"
                         r"pieza|maqueta|three|escena)\b", t):
        nombres += ESTUDIO
    if area == "video" or hab & {"editor-de-video-experto", "clips-virales", "subtitulos-pro", "editar-video"} \
            or re.search(r"\b(video|v[ií]deo|clip|clips|reel|reels|tiktok|shorts|subt[ií]tulo\w*|silencios|muletillas|voz en off|"
                         r"\.mp4|\.mov|lut)\b", t):
        nombres += VIDEO
    if re.search(r"\b(investiga\w*|a fondo|compara\w*|fuentes|noticias|actual\w*|precio\w*|cu[aá]l es (el|la) mejor)\b", t):
        nombres.append("investigar_a_fondo")
    if re.search(r"\b(todos los d[ií]as|cada (semana|d[ií]a|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|\d+ horas)|"
                 r"programa(r)? (una )?tarea|recu[eé]rdame|autom[aá]ticamente)\b", t):
        nombres.append("programar_tarea")
    vistos, salida = set(), []
    for n in nombres:
        if n not in vistos:
            vistos.add(n)
            salida.append(n)
    return salida
