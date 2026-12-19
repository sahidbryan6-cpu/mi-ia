"""Cómo se conecta el modo profesional con Mi IA (cerebro.py) sin reescribirla.

En el lugar donde cerebro.py recibe cada mensaje, se agrega al principio:

    from modo_pro.integracion import atender
    respuesta = atender(mensaje, proyecto=carpeta_actual)
    if respuesta is not None:
        return respuesta
    # ... aquí sigue lo que Mi IA ya hacía

`atender` devuelve None cuando el mensaje es una conversación normal, para que Mi IA responda
como siempre. Solo toma los comandos que empiezan con "/" y, si el usuario lo permite, las tareas
largas de varios pasos.
"""
from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Callable

from .areas import detectar_area
from .nucleo.config import Config
from .nucleo.permisos import Solicitud, preguntar_consola

AYUDA = """Comandos del modo profesional:
  /pro <tarea>                 trabaja por fases en la carpeta actual (planea, hace, verifica, informa)
  /pro en <carpeta> <tarea>    igual, en otra carpeta
  /reanudar <id>               sigue una tarea que quedó a medias
  /tareas                      lista de tareas recientes
  /diagnostico                 revisa RAM, disco, procesos, OneDrive y Ollama (solo lectura)
  /investiga <pregunta>        busca información actual con fuentes y fechas
  /ocr <archivo.pdf|imagen>    lee un PDF escaneado o una foto de un documento
  /video <guion.json>          renderiza un video a partir de un guion
  /traduce <idioma> <texto>    traduce conservando números, enlaces y código
  /instalar <programa ...>     revisa e instala (con tu permiso) node, git, gh, ffmpeg, tesseract
  /lecciones                   lo que he aprendido de tareas anteriores"""

VERBOS = r"\b(crea|creame|haz|hazme|programa|construye|desarrolla|arregla|corrige|refactoriza|edita|monta|configura|migra|automatiza|documenta)\b"
OBJETOS = r"\b(proyecto|pagina|sitio|app|aplicacion|programa|script|api|base de datos|video|informe|documento|manual|presentacion|repositorio|juego|extension|sistema)\b"


def _plano(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def es_tarea_larga(mensaje: str) -> bool:
    p = _plano(mensaje)
    pasos = len(re.findall(r"(^|\n)\s*(\d+[.)]|-|\*)\s", mensaje))
    return bool(re.search(VERBOS, p) and re.search(OBJETOS, p)) or pasos >= 3 or (len(mensaje) > 400 and p.count(".") >= 4)


def atender(mensaje: str, proyecto: str | Path | None = None, config: Config | None = None, cliente=None,
            preguntar: Callable[[Solicitud], bool] = preguntar_consola, mostrar: Callable[[str], None] = print,
            ofrecer_modo_pro: bool = True) -> str | None:
    texto = mensaje.strip()
    config = config or Config.cargar()
    carpeta = Path(proyecto or ".").resolve()
    if not texto.startswith("/"):
        if ofrecer_modo_pro and es_tarea_larga(texto):
            return None if not preguntar(Solicitud("usar el modo profesional",
                                                   "Esta tarea tiene varios pasos. ¿La hago con el modo profesional "
                                                   "(planear, hacer, verificar e informar)?", _riesgo_bajo())) \
                else _trabajar(texto, carpeta, config, cliente, preguntar, mostrar)
        return None
    try:
        partes = shlex.split(texto, posix=True)
    except ValueError:
        partes = texto.split()
    comando, args = partes[0].lower(), partes[1:]
    resto = texto[len(partes[0]):].strip()
    if comando in ("/ayuda", "/help"):
        return AYUDA
    if comando in ("/pro", "/trabajo"):
        if not resto:
            return "Dime la tarea después de /pro. Ejemplo: /pro arregla el error de la función suma y agrega pruebas"
        m = re.match(r"en\s+(\"[^\"]+\"|\S+)\s+(.*)", resto, re.S)
        if m:
            carpeta, resto = Path(m.group(1).strip('"')).resolve(), m.group(2)
        return _trabajar(resto, carpeta, config, cliente, preguntar, mostrar)
    if comando == "/reanudar":
        if not args:
            return "Falta el id. Usa /tareas para verlo."
        from .ciclo.ciclo import ModoPro
        informe, estado = ModoPro(config, cliente, preguntar, mostrar=mostrar).reanudar(args[0])
        return informe.texto() + f"\n\n(id de la tarea: {estado.id})"
    if comando == "/tareas":
        from .nucleo.estado import EstadoTarea
        lista = EstadoTarea.listar(config.ruta_datos / "tareas")[-15:]
        return "\n".join(f"{t['id']} · {'✓' if t['terminado'] else '…'} {t['fase']} · {t['pedido']}" for t in lista) or "No hay tareas guardadas."
    if comando == "/diagnostico":
        from .herramientas.sistema import diagnostico, informe_texto
        return informe_texto(diagnostico(config.ollama_url))
    if comando == "/investiga":
        from .areas.investigacion import Investigador, citar
        inv = Investigador(searxng=config.searxng_url, feeds=config.feeds_noticias, permitir_red=config.permitir_internet_lectura)
        res = inv.investigar(resto)
        cuerpo = "\n\n".join(f"[{i}] {h.texto[:400]}" for i, h in enumerate(res.hallazgos[:5], 1))
        return (cuerpo + "\n\n" if cuerpo else "") + citar(res)
    if comando == "/ocr":
        from .areas.ocr import ocr_imagen, ocr_pdf
        ruta = Path(resto.strip('"'))
        r = ocr_pdf(ruta) if ruta.suffix.lower() == ".pdf" else ocr_imagen(ruta)
        return r.texto[:6000] + ("\n\nAvisos:\n- " + "\n- ".join(r.avisos) if r.avisos else "")
    if comando == "/video":
        import json
        from .areas.video import Guion, renderizar, verificar_video
        g = Guion.desde_dict(json.loads(Path(resto.strip('"')).read_text(encoding="utf-8")))
        salida = Path(resto.strip('"')).with_suffix(".mp4")
        r = renderizar(g, salida, nota=mostrar)
        ok, problemas, info = verificar_video(salida, g)
        return f"Video: {r['video']} ({info['ancho']}×{info['alto']}, {info['duracion']} s, {info['fps']} fps)\n" + \
               ("✓ Comprobado con ffprobe" if ok else "⚠ " + "; ".join(problemas))
    if comando == "/traduce":
        if len(args) < 2:
            return "Uso: /traduce en Hola, ¿cómo estás?"
        from .areas.idiomas import traducir
        from .nucleo.llm import ClienteOllama, Modelos
        cli = cliente or ClienteOllama(config.ollama_url)
        from .nucleo.vigilante import ram_libre_gb
        modelo = Modelos(cli, config.modelo_general, leer_ram=ram_libre_gb).para("general")
        r = traducir(cli, modelo, resto[len(args[0]):].strip(), args[0])
        return r["texto"] + ("" if r["ok"] else "\n\n⚠ Revisa la traducción: " + ", ".join(r["protegidos_perdidos"] or ["idioma dudoso"]))
    if comando == "/instalar":
        from .herramientas.comandos import Comandos
        from .herramientas.instalador import CATALOGO, ejecutar_plan, planear, texto_plan
        from .nucleo.permisos import Politica
        programas = [a for a in args if a in CATALOGO]
        paquetes = [a for a in args if a not in CATALOGO]
        plan = planear(programas, paquetes)
        mostrar("Plan de instalación:\n" + texto_plan(plan))
        resultado = ejecutar_plan(plan, Comandos(Politica([str(carpeta)], preguntar)), str(carpeta))
        return "\n".join(f"{'✓' if p.ok else '✗'} {p.nombre}: {p.resultado}" for p in resultado)
    if comando == "/lecciones":
        from .ciclo.lecciones import Lecciones
        items = Lecciones(config.ruta("lecciones.json")).items
        return "\n".join(f"- ({i['veces']}×) {i['texto']}" for i in items[:30]) or "Todavía no hay lecciones."
    return None


def _riesgo_bajo():
    from .nucleo.permisos import Riesgo
    return Riesgo.LECTURA


def _trabajar(pedido: str, carpeta: Path, config: Config, cliente, preguntar, mostrar) -> str:
    from .ciclo.ciclo import ModoPro
    informe, estado = ModoPro(config, cliente, preguntar, mostrar=mostrar).trabajar(pedido, carpeta, detectar_area(pedido))
    return informe.texto() + f"\n\n(id de la tarea: {estado.id})"
