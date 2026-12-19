"""Herramientas de la versión 7: estudio de diseño, editor de video y forma de trabajar (plan y especialistas).

Siguen las mismas reglas que herramientas_ia.py: descripción clara, permiso según riesgo, respuesta corta con lo que
se comprobó, y "ERROR: …" con el motivo para que el modelo cambie de enfoque. Cada herramienta que produce un archivo
lo **revisa con su rúbrica** antes de responder (render: medidas y calificación; 2D: contraste, márgenes, zonas
seguras; pieza 3D: malla cerrada y voladizos; video: formato, volumen, silencios, negros) y lo agrega a
`Entorno.creados` para que el revisor de entregas lo vea.
"""
from __future__ import annotations

import json
from pathlib import Path

from .motor.herramientas import CajaHerramientas, herramienta
from .nucleo.permisos import Riesgo

ESTUDIO = ["catalogo_estudio", "render_3d", "pagina_3d", "pieza_3d", "diseno_2d", "criticar_diseno"]
VIDEO = ["editar_video_hablado", "clips_de_video", "subtitular", "quitar_silencios", "color_video", "revisar_video", "voz_en_off"]
METODO = ["marcar_paso", "delegar"]


def _dict(valor) -> dict:
    if isinstance(valor, dict):
        return valor
    if isinstance(valor, str) and valor.strip().startswith("{"):
        return json.loads(valor)
    raise ValueError("se esperaba un objeto JSON")


def registrar_v7(caja: CajaHerramientas, e) -> CajaHerramientas:
    def sin_ram(nombre: str) -> str:
        """Versión 8: una tarea pesada no arranca si la PC no tiene RAM libre suficiente."""
        from .nube.ligero import puede_trabajo_pesado
        leer = getattr(e, "leer_ram", None)
        try:
            return puede_trabajo_pesado(nombre, leer() if leer else None)
        except Exception:
            return ""

    def creado(ruta, ok=True, vista=None):
        e.creados.append(str(ruta))
        e.evento("archivo", {"ruta": str(ruta), "ok": ok, "vista": vista})

    def salida_junto(video: str, sufijo: str, ext: str = ".mp4") -> Path:
        v = e.ruta(video)
        return v.with_name(v.stem + sufijo + ext)

    # ------------------------------------------------------------------ estudio
    @herramienta(nombre="catalogo_estudio")
    def catalogo_estudio() -> str:
        """Lista las plantillas del estudio: luces, lentes, ángulos, encuadres, materiales, fondos, calidades, formatos 2D,
        plantillas de carteles y de piezas para impresión 3D. Úsala antes de describir una escena o un diseño."""
        from .estudio.grafico2d import FORMATOS_2D, PLANTILLAS_2D
        from .estudio.impresion3d import PLANTILLAS
        from .estudio.presets import catalogo
        return (catalogo() + "\nFormatos 2D: " + ", ".join(f"{k} {a}x{b}" for k, (a, b) in FORMATOS_2D.items()) +
                "\nPlantillas 2D: " + ", ".join(PLANTILLAS_2D) + "\nPiezas 3D: " +
                "; ".join(f"{k} ({', '.join(f'{p}={v}' for p, v in d['parametros'].items())})" for k, d in PLANTILLAS.items()))

    @herramienta(Riesgo.ESCRITURA, nombre="render_3d")
    def render_3d(escena: dict, salida: str = "render.png", calidad_final: str = "revision", rondas: int = 3) -> str:
        """Renderiza una escena 3D con Blender como un estudio profesional: borradores medidos y corregidos solos
        (exposición, encuadre, separación, ruido) y luego el render final con su archivo .blend editable.

        escena: objetos, luces (plantilla), camara (angulo, lente, encuadre), fondo y render (calidad, formato); ver catalogo_estudio
        salida: archivo PNG final
        calidad_final: prueba, borrador, revision o final
        rondas: cuántas rondas de borrador y corrección (1 a 5)
        """
        if (falta := sin_ram("render_3d")):
            return falta
        from .estudio.escena import ErrorEscena
        from .estudio.revision_render import producir
        try:
            res = producir(_dict(escena), e.ruta(salida), rondas=max(1, min(5, int(rondas))), calidad_final=calidad_final,
                           al_evento=e.evento)
        except (ErrorEscena, ValueError) as err:
            return f"ERROR: {err}"
        if res.final and res.final.ok:
            creado(res.final.png, True, res.final.png)
            if res.final.blend:
                e.creados.append(str(res.final.blend))
        return res.texto() if res.ok else "ERROR: " + res.texto()

    @herramienta(Riesgo.ESCRITURA, nombre="pagina_3d")
    def pagina_3d(escena: dict, carpeta: str = "escena3d") -> str:
        """Crea una página web con una escena 3D interactiva (Three.js, funciona sin internet) y la prueba en un navegador
        real: cuadros por segundo, triángulos, errores y una captura.

        escena: titulo, objetos (primitiva, revolucion o importar un .glb; un logo 3D se importa como .glb), luces, fondo, autogiro
        carpeta: carpeta donde se guarda la página (index.html)
        """
        if (falta := sin_ram("pagina_3d")):
            return falta
        from .estudio import web3d
        try:
            index = web3d.generar(_dict(escena), e.ruta(carpeta))
        except ValueError as err:
            return f"ERROR: {err}"
        try:
            rev = web3d.revisar(index.parent)
            creado(index, rev.ok, rev.captura)
            return f"Página: {index}\n{rev.texto()}"
        except Exception as err:      # sin Playwright/Chromium: la página existe pero no se pudo probar
            creado(index, True)
            return f"Página: {index}\nNo pude probarla en un navegador ({type(err).__name__}: {err}). Ábrela con doble clic para verla."

    @herramienta(Riesgo.ESCRITURA, nombre="pieza_3d")
    def pieza_3d(plantilla: str, parametros: dict | None = None, nombre: str = "pieza") -> str:
        """Diseña una pieza para impresión 3D desde una plantilla paramétrica (medidas en mm), genera el .scad, la convierte
        a STL con OpenSCAD y revisa que se pueda imprimir (malla cerrada, voladizos, que quepa en la cama, gramos).

        plantilla: soporte_celular, caja_con_tapa, placa_con_texto, gancho_pared u organizador
        parametros: medidas y texto, por ejemplo {"ancho": 80, "pared": 2}
        nombre: nombre base de los archivos
        """
        from .estudio import impresion3d as I
        params = _dict(parametros or {})
        problemas = I.validar(plantilla, params)
        if problemas:
            return "ERROR: " + "; ".join(problemas)
        scad = e.ruta(nombre + ".scad")
        scad.write_text(I.scad(plantilla, params), encoding="utf-8")
        creado(scad)
        stl = scad.with_suffix(".stl")
        ok, msg = I.a_stl(scad, stl)
        if not ok:
            return f"Guardé {scad.name}. No generé el STL: {msg}"
        rev = I.revisar_stl(stl)
        creado(stl, rev.ok)
        return f"Archivos: {scad.name}, {stl.name}\n{rev.texto()}"

    @herramienta(Riesgo.ESCRITURA, nombre="diseno_2d")
    def diseno_2d(diseno: dict, salida: str = "diseno") -> str:
        """Diseña un cartel, post, historia o banner con reglas de diseñador (jerarquía, contraste, márgenes, zonas seguras)
        y lo revisa con su rúbrica. Entrega PNG, PDF y SVG.

        diseno: formato (post, historia, carta, banner, presentacion), plantilla (anuncio, evento, cita, producto, dato), marca y contenido
        salida: nombre base de los archivos, sin extensión
        """
        from .estudio.grafico2d import disenar, revisar
        try:
            spec = _dict(diseno)
            d, rutas = disenar(spec, e.ruta(salida))
        except (ValueError, KeyError) as err:
            return f"ERROR: {err}"
        rev = revisar(d, rutas, spec.get("formato", "post"))
        creado(rutas["png"], rev.aprobado, rutas["png"])
        return f"Archivos: {', '.join(Path(rutas[k]).name for k in ('png', 'pdf', 'svg') if rutas.get(k))}\n{rev.texto()}"

    @herramienta(nombre="criticar_diseno")
    def criticar_diseno(ruta: str, pedido: str, tipo: str = "render") -> str:
        """Pide a un director de arte (el modelo con visión) que critique una imagen con una rúbrica profesional y diga qué
        cambiar, con números. Úsala después de render_3d o diseno_2d si el usuario pidió calidad alta.

        ruta: imagen a criticar
        pedido: lo que pidió el usuario
        tipo: render o grafico
        """
        from .estudio.critico import criticar_local
        from .estudio.medir import medir
        try:
            m = medir(e.ruta(ruta))
            medidas = (f"brillo medio {m.media:.2f}, quemado {m.quemado:.1%}, empastado {m.empastado:.1%}, contraste {m.contraste:.2f}, "
                        f"ruido {m.ruido:.3f}, separación sujeto/fondo {m.separacion:.2f}")
        except Exception:
            medidas = ""
        return criticar_local(e.motor, e.modelo_vision, e.ruta(ruta), pedido, tipo, medidas).texto()

    # ------------------------------------------------------------------ video
    @herramienta(Riesgo.ESCRITURA, nombre="editar_video_hablado")
    def editar_video_hablado(video: str, salida: str = "", look: str = "", color_marca: str = "#facc15",
                             destino: str = "tiktok", srt: str = "") -> str:
        """Edita un video de alguien hablando como editor profesional: quita silencios y muletillas, lo pasa a vertical
        siguiendo la cara, pone subtítulos palabra por palabra, color y volumen de plataforma, y lo revisa.

        video: archivo de video
        salida: archivo final (si se omite: <video>_editado.mp4)
        look: color opcional (calido, frio, contraste, cine, blanco_negro, desaturado, verano)
        color_marca: color de la palabra resaltada en los subtítulos
        destino: tiktok, reels, shorts, youtube o clase
        srt: subtítulos ya hechos (si no, se transcribe con Whisper en tu PC)
        """
        if (falta := sin_ram("editar_video_hablado")):
            return falta
        from .video_pro.recetas import video_hablado_vertical
        destino_ruta = e.ruta(salida) if salida else salida_junto(video, "_editado")
        try:
            res = video_hablado_vertical(e.ruta(video), destino_ruta, srt=e.ruta(srt) if srt else None,
                                         transcriptor=getattr(e, "transcriptor", None), detector=getattr(e, "detector", None),
                                         look=look, color_marca=color_marca, destino=destino, al_evento=e.evento)
        except Exception as err:
            return f"ERROR: {type(err).__name__}: {err}"
        for s, r in zip(res.salidas, res.revisiones):
            creado(s, r.aprobado)
        return res.texto()

    @herramienta(Riesgo.ESCRITURA, nombre="clips_de_video")
    def clips_de_video(video: str, cuantos: int = 3, carpeta: str = "clips", minimo: float = 15, maximo: float = 60, srt: str = "") -> str:
        """Saca los mejores clips cortos de un video largo (frases con gancho, energía de la voz), verticales y con
        subtítulos, y revisa cada uno.

        video: video largo
        cuantos: cuántos clips (1 a 10)
        carpeta: dónde guardarlos
        minimo: duración mínima de cada clip en segundos
        maximo: duración máxima de cada clip en segundos
        srt: subtítulos ya hechos (opcional)
        """
        if (falta := sin_ram("clips_de_video")):
            return falta
        from .video_pro.recetas import clips_de_video_largo
        try:
            res = clips_de_video_largo(e.ruta(video), e.ruta(carpeta), max(1, min(10, int(cuantos))), srt=e.ruta(srt) if srt else None,
                                       transcriptor=getattr(e, "transcriptor", None), detector=getattr(e, "detector", None),
                                       minimo=float(minimo), maximo=float(maximo), al_evento=e.evento)
        except Exception as err:
            return f"ERROR: {type(err).__name__}: {err}"
        for s, r in zip(res.salidas, res.revisiones):
            creado(s, r.aprobado)
        return res.texto()

    @herramienta(Riesgo.ESCRITURA, nombre="subtitular")
    def subtitular(video: str, salida: str = "", estilo: str = "tiktok", color_marca: str = "#facc15", srt: str = "") -> str:
        """Pone subtítulos a un video (palabra por palabra en estilo tiktok, o limpio o clase), dentro de la zona segura,
        y guarda también el .srt.

        video: archivo de video
        salida: archivo final (si se omite: <video>_subtitulado.mp4)
        estilo: tiktok, limpio o clase
        color_marca: color de la palabra resaltada
        srt: subtítulos ya hechos (si no, se transcribe en tu PC)
        """
        if (falta := sin_ram("subtitular")):
            return falta
        from .video_pro import subtitulos as S
        from .video_pro.medios import info
        from .video_pro.transcribir import desde_srt, transcribir
        try:
            t = desde_srt(e.ruta(srt)) if srt else transcribir(e.ruta(video), motor=getattr(e, "transcriptor", None))
        except Exception as err:
            return f"ERROR: no pude transcribir: {err}"
        d = info(e.ruta(video))
        texto_ass = S.ass(t, d["ancho"], d["alto"], estilo, color_marca)
        problemas = S.revisar_zona_segura(texto_ass, d["alto"], vertical=d["alto"] > d["ancho"])
        destino = e.ruta(salida) if salida else salida_junto(video, "_subtitulado")
        archivo_ass = destino.with_suffix(".ass")
        archivo_ass.write_text(texto_ass, encoding="utf-8")
        destino.with_suffix(".srt").write_text(S.srt(t), encoding="utf-8")
        try:
            S.quemar(e.ruta(video), archivo_ass, destino)
        except Exception as err:
            return f"ERROR: {err}"
        creado(destino, not problemas)
        return (f"Listo: {destino.name} y {destino.with_suffix('.srt').name} ({len(t.palabras)} palabras)."
                + (" Problemas: " + "; ".join(problemas) if problemas else " Subtítulos dentro de la zona segura."))

    @herramienta(Riesgo.ESCRITURA, nombre="quitar_silencios")
    def quitar_silencios(video: str, salida: str = "", quitar_muletillas: bool = True, umbral_db: float = -35) -> str:
        """Quita los silencios (y las muletillas aisladas como "eh", "este…", si hay transcripción) de un video, dejando
        un respiro natural entre frases.

        video: archivo de video
        salida: archivo final (si se omite: <video>_sin_silencios.mp4)
        quitar_muletillas: también quitar muletillas
        umbral_db: volumen debajo del cual se considera silencio
        """
        if (falta := sin_ram("quitar_silencios")):
            return falta
        from .video_pro.silencios import aplicar, planear
        from .video_pro.transcribir import transcribir
        t = None
        if quitar_muletillas:
            try:
                t = transcribir(e.ruta(video), motor=getattr(e, "transcriptor", None))
            except Exception:
                t = None
        plan = planear(e.ruta(video), t, umbral_db=float(umbral_db), quitar_muletillas=quitar_muletillas)
        destino = e.ruta(salida) if salida else salida_junto(video, "_sin_silencios")
        try:
            aplicar(e.ruta(video), plan, destino)
        except Exception as err:
            return f"ERROR: {err}"
        creado(destino)
        return plan.texto() + ("" if t or not quitar_muletillas else " (Sin transcripción: solo quité silencios.)")

    @herramienta(Riesgo.ESCRITURA, nombre="color_video")
    def color_video(video: str, look: str, salida: str = "", intensidad: float = 0.6) -> str:
        """Aplica una corrección de color con una LUT (.cube) y guarda la LUT para usarla en otros programas.

        video: archivo de video
        look: calido, frio, contraste, cine, blanco_negro, desaturado o verano
        salida: archivo final (si se omite: <video>_<look>.mp4)
        intensidad: fuerza del look de 0 a 1
        """
        if (falta := sin_ram("color_video")):
            return falta
        from .video_pro.color import LOOKS, aplicar, crear_cube
        if look not in LOOKS:
            return f"ERROR: look '{look}' no existe (usa: {', '.join(LOOKS)})"
        destino = e.ruta(salida) if salida else salida_junto(video, "_" + look)
        cube = crear_cube(look, destino.with_suffix(".cube"), float(intensidad))
        try:
            aplicar(e.ruta(video), cube, destino)
        except Exception as err:
            return f"ERROR: {err}"
        creado(destino)
        return f"Listo: {destino.name} (LUT {cube.name}, intensidad {float(intensidad):.0%})."

    @herramienta(nombre="revisar_video")
    def revisar_video(video: str, destino: str = "tiktok", duracion_pedida: float = 0) -> str:
        """Revisa un video con la rúbrica de un editor: formato y resolución para la plataforma, duración, volumen (LUFS),
        picos, silencio al inicio, cuadros negros o congelados y ritmo de cortes.

        video: archivo a revisar
        destino: tiktok, reels, shorts, youtube o clase
        duracion_pedida: segundos que pidió el usuario (0 si no pidió)
        """
        from .video_pro.revision import revisar
        try:
            return revisar(e.ruta(video), destino, float(duracion_pedida) or None).texto()
        except Exception as err:
            return f"ERROR: {err}"

    @herramienta(Riesgo.ESCRITURA, nombre="voz_en_off")
    def voz_en_off(texto: str, salida: str = "voz.wav", musica: str = "") -> str:
        """Genera una voz en off en español en tu PC (Piper o la voz de Windows), con volumen normalizado; si das música,
        la mezcla bajándola automáticamente cuando habla la voz.

        texto: lo que dirá la voz
        salida: archivo de audio
        musica: archivo de música de fondo (opcional)
        """
        if (falta := sin_ram("voz_en_off")):
            return falta
        from .video_pro.voz import hablar, mezclar_con_musica
        destino = e.ruta(salida)
        try:
            r = hablar(texto, destino)
        except Exception as err:
            return f"ERROR: {err}"
        final = destino
        if musica:
            final = destino.with_name(destino.stem + "_con_musica.wav")
            mezclar_con_musica(destino, e.ruta(musica), final)
        creado(final)
        return f"Listo: {final.name} (voz: {r.get('motor', '?')})."

    # ------------------------------------------------------------------ método
    @herramienta(nombre="marcar_paso")
    def marcar_paso(numero: int, estado: str = "hecho", nota: str = "") -> str:
        """Marca un paso del plan como en curso, hecho, con fallo u omitido. Úsala al empezar y al terminar cada paso.

        numero: número del paso
        estado: en_curso, hecho, fallo u omitido
        nota: qué se hizo o por qué falló (corto)
        """
        plan = getattr(e, "plan", None)
        if plan is None:
            return "ERROR: no hay un plan activo"
        return plan.marcar(int(numero), estado, nota)

    @herramienta(nombre="delegar")
    def delegar(rol: str, tarea: str) -> str:
        """Encarga una parte del trabajo a un especialista con contexto limpio y solo sus herramientas: investigador,
        lector, programador, redactor, critico o disenador. Devuelve su resultado. Úsala para partes grandes e
        independientes; dale toda la información que necesita, porque no ve esta conversación.

        rol: investigador, lector, programador, redactor, critico o disenador
        tarea: qué debe hacer, con los datos, archivos y criterios de terminado
        """
        delegar_fn = getattr(e, "delegar", None)
        if delegar_fn is None:
            return "ERROR: los especialistas no están disponibles en este modo"
        return delegar_fn(rol, tarea)

    @herramienta(Riesgo.RED, nombre="investigar_a_fondo")
    def investigar_a_fondo(pregunta: str, profundidad: str = "normal") -> str:
        """Investiga una pregunta en internet como un investigador: varias búsquedas, lee las mejores páginas, resume cada
        una y escribe la respuesta citando las fuentes [n]. Úsala para comparar, para datos actuales o cuando una sola
        búsqueda no basta.

        pregunta: lo que hay que averiguar, completo
        profundidad: rapida (2 búsquedas, 3 páginas), normal (3 y 6) o profunda (4 y 9)
        """
        from .lector_web import leer_pagina as leer_web
        from .nube.investigar import investigar
        n_consultas, n_paginas = {"rapida": (2, 3), "profunda": (4, 9)}.get(profundidad, (3, 6))
        leer_url = e.leer_url or leer_web

        def leer(url):
            return leer_url(url).para_el_modelo()

        def chat(modelo, mensajes, formato=None):
            return e.motor.chat(modelo, mensajes, formato=formato, temperatura=0.2)
        inv = investigar(pregunta, e.buscador.buscar, leer, chat, e.modelo_rapido or e.modelo, e.modelo or e.modelo_rapido,
                         consultas=n_consultas, paginas=n_paginas, al_evento=e.evento)
        return inv.texto()

    for h in (investigar_a_fondo, catalogo_estudio, render_3d, pagina_3d, pieza_3d, diseno_2d, criticar_diseno, editar_video_hablado, clips_de_video,
              subtitular, quitar_silencios, color_video, revisar_video, voz_en_off, marcar_paso, delegar):
        caja.registrar(h)
    return caja
