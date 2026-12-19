"""El cerebro: decide qué pieza responde cada mensaje y devuelve la respuesta en eventos.

Orden de decisión (de lo más concreto a lo más general):
  1. ¿Trae archivos adjuntos?        → ver la imagen / editarla, o abrir el documento y resumirlo/responder
  2. ¿Pide otra versión de la imagen? → volver a pintar con otra semilla
  3. ¿Pide generar una imagen?        → pintor procedural
  4. ¿Pide crear un archivo?          → redactor + exportar (docx, pdf, html, md, txt, csv)
  5. ¿Pide editar/analizar la última imagen o preguntar por el último archivo?
  6. ¿Es un problema (cuenta, ecuación, unidades, fechas)? → motor de razonamiento
  7. Charla (red de intenciones), escribir (GPT) o pregunta (buscador + lector)
Versión 7 (modo_pro.asistente, con config.USAR_V7): los comandos (/…), los archivos de Office, los datos actuales,
la programación y todo pedido de trabajo van al asistente experto (herramientas, plan, criterios medidos, revisión e
informe). Las preguntas de enciclopedia con buena evidencia siguen con la Wikipedia propia y sus citas.
Eventos: modo, pasos, texto, imagen, archivo, vista, fuentes, contexto, error, fin, y del asistente: aviso, plan,
permiso, reemplazar.
"""
from __future__ import annotations

import io
import random
import re
import subprocess
import threading
from typing import Iterator

import numpy as np

import config
from . import archivos, llm
from .imagenes import abrir as abrir_imagen
from .intenciones import RedIntenciones, cargar_datos
from .asistente_web import PuenteAsistente, nombre_conversacion
from .nube_web import ErrorPrivacidad, NubeWeb
from .lector import extraer_tema, responder
from .memoria import RE_OLVIDAR, RE_RECORDAR, RE_TODO, Memoria
from .modo_pro_web import COMANDOS_CON_PERMISOS, atender_rapido, comando_de
from .razon import razonar
from .texto import normalizar, oraciones, terminos

CHARLA = {"saludo", "despedida", "gracias", "identidad", "capacidades", "estado", "creador", "chiste", "insulto"}
CONFIANZA_CHARLA = 0.6
CONFIANZA_GENERAR = 0.5
TOKENS_A_GENERAR = 2000  # sin límite práctico: para cuando termina la idea
TEMA_GENERAR = re.compile(r"(?:sobre|acerca de|de la|del|de los|de las|de)\s+(.+?)[.?!]*$", re.I)

VERBO_CREAR = r"(?:crea|creame|haz|hazme|genera|generame|escribe|escribeme|redacta|redactame|prepara|elabora|exporta|guarda|dame|quiero)"
PIDE_IMAGEN = re.compile(rf"\b(?:{VERBO_CREAR}|dibuja|dibujame|pinta|pintame|disena|diseña|muestrame|imagina)\b.*"
                         r"\b(?:imagen|imagenes|dibujo|foto|ilustracion|paisaje|cuadro|fondo|wallpaper|escena|arte|pintura|poster)\b"
                         r"|^(?:dibuja|dibujame|pinta|pintame|imagina)\b")
PIDE_ARCHIVO = re.compile(rf"\b{VERBO_CREAR}\b.*\b(?:informe|reporte|documento|archivo|ficha|trabajo|word|docx|pdf|html|"
                          r"pagina web|csv|txt|markdown|md|monografia|ensayo)\b")
PIDE_DISENO = re.compile(rf"\b(?:{VERBO_CREAR}|disena|diseña|disename)\b.*\b(?:poster|cartel|afiche|flyer|volante|infografia|"
                         r"presentacion|diapositivas?)\b")
PIDE_MEDIO = re.compile(r"\b(?:video|videos|mp4|mov|webm|clip|reel|reels|tiktok|animacion|gif|audio|audios|mp3|wav|"
                        r"podcast|cancion|musica|voz|narracion|locucion|sonido|jingle|subtitulos)\b")
NOMBRA_DIBUJO = re.compile(r"\b(?:imagen|imagenes|dibujo|foto|ilustracion|pintura|wallpaper|paisaje|cuadro)\b")
# Office de verdad (Word/Excel/PowerPoint comprobados) lo hace el asistente de la versión 7
PIDE_OFFICE = re.compile(r"\b(?:word|docx|excel|xlsx|hoja de calculo|powerpoint|pptx|diapositivas?|presentacion)\b")
FORMATO_MI_IA = re.compile(r"\b(?:pdf|png|html|markdown|txt|csv|poster|cartel|infografia)\b")
PIDE_CODIGO = re.compile(r"\b(codigo|programa|script|funcion|python|javascript|html|css|java|sql|c\+\+|bug|error)\b")
CONFIANZA_ENCICLOPEDIA = 0.45
PLATICA = re.compile(r"^\W*(hola|buen[oa]s?( d[ií]as| tardes| noches)?|qu[eé] (tal|onda|hay)|hey|saludos|gracias|muchas gracias|"
                     r"adi[oó]s|bye|nos vemos|ok|okey|vale|perfecto|genial|s[ií]|no|c[oó]mo (est[aá]s|te va|andas)|"
                     r"qui[eé]n eres|c[oó]mo te llamas)\b", re.I)
SABER = re.compile(r"\b(qu[eé] es|qui[eé]n (fue|era|es [A-ZÁÉÍÓÚ])|cu[aá]ndo|d[oó]nde|por qu[eé]|expl[ií]ca|historia|significa)\b", re.I)


def es_platica(mensaje: str) -> bool:
    """Saludo, agradecimiento o charla corta: no necesita la enciclopedia."""
    texto = mensaje.strip()
    return len(texto.split()) <= 8 and bool(PLATICA.match(texto)) and not SABER.search(texto)


def pide_documento(n: str) -> bool:
    """¿El mensaje (normalizado) pide un documento o pieza de diseño en vez de un dibujo?
    Un formato o tipo de documento explícito (PDF, Word, informe…) siempre gana; un póster o
    infografía gana salvo que el mensaje diga claramente «imagen», «dibujo» o «foto»."""
    return bool(PIDE_ARCHIVO.search(n) or (PIDE_DISENO.search(n) and not NOMBRA_DIBUJO.search(n)))
OTRA_VERSION = re.compile(r"\b(otra version|otra variante|otra parecida|otra igual|otra mas|cambia la semilla|repitela|otra vez)\b")
VERBO_EDITAR = re.compile(r"\b(hazla|hazle|haz|ponle|pon|ponla|convierte|conviertela|aplica|aplicale|dale|gira|girala|rota|"
                          r"rotala|voltea|volteala|recorta|recortala|redimensiona|cambia|quitale|aumenta|sube|baja|invierte|"
                          r"desenfoca|desenfocala|enfoca|pixela|pixelala|aclara|aclarala|oscurece|oscurecela|edita|editala|mejora|"
                          r"mejorala|filtro|efecto|ahora)\b")
PIDE_ANALISIS = re.compile(r"\b(describe|describela|analiza|analizala|que ves|que hay|que es esto|que contiene|colores|"
                           r"que objeto|reconoce|mira|observa)\b")
PIDE_RESUMEN = re.compile(r"\b(resume|resumen|resumelo|resumir|de que trata|ideas principales|lo importante|explicame el archivo)\b")
FORMATOS = [("docx", r"\bword\b|docx"), ("pdf", r"\bpdf\b"), ("html", r"html|pagina web"), ("csv", r"\bcsv\b|excel|hoja de calculo"),
            ("txt", r"\btxt\b|texto plano|bloc de notas"), ("md", r"markdown|\bmd\b")]
CONTENIDO_LITERAL = re.compile(r"(?:que diga|que contenga|con el texto|con el contenido|con esto|que ponga)\s*:?\s*(.+)$", re.I | re.S)
TEMA_ARCHIVO = re.compile(r"(?:sobre|acerca de|del tema|de)\s+(?:el |la |los |las |un |una )?(.+?)"
                          r"(?:\s+en (?:formato )?(?:word|pdf|html|csv|txt|markdown|md|docx))?\s*[.?!]*$", re.I)


def _png(img: np.ndarray) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(buf, format="PNG", optimize=True)
    return buf.getvalue()


class Cerebro:
    def __init__(self):
        self.estado: dict[str, str] = {}
        self.respuestas = {k: v.get("respuestas", []) for k, v in cargar_datos(config.INTENCIONES_JSON).items()}
        self.intenciones = self._cargar(lambda: RedIntenciones.cargar(config.MODELO_INTENCIONES), "intenciones",
                                        config.MODELO_INTENCIONES)
        # La Wikipedia propia ocupa ~1.5 GB de RAM: se abre la primera vez que de verdad se usa, no al arrancar.
        self._buscador = None
        self._buscador_intentado = False
        self._candado_buscador = threading.Lock()
        self.estado["buscador"] = ("se abre al usarla" if (config.INDICE_DIR / "bm25.npz").exists() else "falta entrenar")
        self.gpt, self.bpe = self._cargar(self._abrir_gpt, "gpt", config.MODELO_GPT) or (None, None)
        self.ojos = self._cargar(self._abrir_ojos, "vision", config.MODELO_VISION)
        self.estado["razonamiento"] = "listo"
        self.memoria = Memoria(config.MEMORIA)
        self.estado["memoria"] = f"{len(self.memoria.recuerdos)} recuerdos" if self.memoria.activa else "desactivada"
        self.estado["imagenes"] = "listo"
        self.estado["archivos"] = "listo"
        self._candado = threading.Lock()
        self.asistente = PuenteAsistente()          # versión 7: se crea la primera vez que se usa
        self.nube = NubeWeb()                       # versión 8: con token, la plática piensa en GitHub Models
        self._conversacion = "web"

    def _cargar(self, fabrica, nombre, ruta):
        if not ruta.exists():
            self.estado[nombre] = "falta entrenar"
            return None
        try:
            objeto = fabrica()
            self.estado[nombre] = "listo"
            return objeto
        except Exception as e:  # noqa: BLE001 (se informa en /api/estado)
            self.estado[nombre] = f"error: {e}"
            return None

    @property
    def buscador(self):
        """La enciclopedia propia, abierta en el primer uso (cuesta ~1.5 GB de RAM)."""
        if getattr(self, "_buscador", None) is None and not getattr(self, "_buscador_intentado", True):
            with self._candado_buscador:
                if not self._buscador_intentado:
                    self._buscador_intentado = True
                    self._buscador = self._cargar(self._abrir_buscador, "buscador", config.INDICE_DIR / "bm25.npz")
        return getattr(self, "_buscador", None)

    @buscador.setter
    def buscador(self, valor) -> None:
        self._buscador, self._buscador_intentado = valor, True

    def recargar_ojos(self) -> None:
        """Permite usar los ojos en cuanto termina su entrenamiento, sin reiniciar."""
        if not config.MODELO_VISION.exists():
            return
        fecha = config.MODELO_VISION.stat().st_mtime
        if self.ojos is None or fecha != getattr(self, "_fecha_ojos", None):
            self._fecha_ojos = fecha
            self.ojos = self._cargar(self._abrir_ojos, "vision", config.MODELO_VISION)
            if self.ojos is not None and self.ojos.precision:
                self.estado["vision"] = f"listo ({self.ojos.precision:.0%} de acierto)"

    @staticmethod
    def _abrir_buscador():
        from .buscador import Buscador
        return Buscador(config.INDICE_DIR, config.PASAJES)

    @staticmethod
    def _abrir_ojos():
        from .vision import Ojos
        return Ojos(config.MODELO_VISION)

    @staticmethod
    def _abrir_gpt():
        import torch
        from .bpe import BPE
        from .gpt import GPT
        torch.set_num_threads(4)
        ck = torch.load(config.MODELO_GPT, map_location="cpu")
        cfg = ck["config"]
        modelo = GPT(ck["vocab"], cfg["capas"], cfg["cabezas"], cfg["dim"], cfg["contexto"], 0.0)
        modelo.load_state_dict(ck["modelo"])
        modelo.eval()
        return modelo, BPE.cargar(config.TOKENIZADOR)

    # ------------------------------------------------------------------ decisión
    def clasificar(self, mensaje: str) -> str:
        if self.intenciones is None:
            return "pregunta"
        intencion, confianza = self.intenciones.predecir(mensaje)
        if intencion in CHARLA and confianza >= CONFIANZA_CHARLA:
            return intencion
        if intencion == "generar" and confianza >= CONFIANZA_GENERAR:
            return "generar"
        return "pregunta"  # ante la duda, buscar es lo más seguro

    def responder(self, mensaje: str, tema_anterior: str | None = None, adjuntos: list[str] | None = None,
                  contexto: dict | None = None, historial: list[dict] | None = None,
                  conversacion: str | None = None) -> Iterator[dict]:
        mensaje = mensaje.strip()
        contexto = contexto or {}
        self._historial = historial or []
        self._conversacion = nombre_conversacion(conversacion)
        self.modelo_llm = llm.disponible()
        self.estado["cerebro"] = f"listo ({self.modelo_llm})" if self.modelo_llm else "apagado (abre Ollama)"
        adjuntos = [a for a in (adjuntos or []) if archivos.ruta_de(a)]
        if not mensaje and not adjuntos:
            return
        if mensaje.startswith("/") and not adjuntos and comando_de(mensaje) not in COMANDOS_CON_PERMISOS \
                and self._usar_v7():  # comandos del asistente v7 (/recuerda, /examen, /proyecto…) y de la versión 5
            yield from self.asistente.conversar(mensaje, self._conversacion)
            yield {"tipo": "fin"}
            return
        if mensaje.startswith("/") and not adjuntos:  # modo profesional (/pro con avance) o sin la versión 7
            evento = atender_rapido(mensaje)
            if evento is not None:
                yield {"tipo": "modo", "modo": "pro"}
                yield evento
                yield {"tipo": "fin"}
                return
        yield from self._decidir(mensaje, normalizar(mensaje), tema_anterior, adjuntos, contexto)
        yield {"tipo": "fin"}

    # ------------------------------------------------------------------ cerebro conversacional (LLM local)
    def _llm(self, mensaje: str, contexto_extra: str = "", modo: str = "cerebro", imagenes: list[str] | None = None,
             modelo: str | None = None) -> Iterator[dict]:
        yield {"tipo": "modo", "modo": modo}
        creado = getattr(getattr(self, "asistente", None), "ya_creado", None)   # versión 9: lecciones y pendientes también aquí
        mente = getattr(creado() if creado else None, "mente", None)
        conversacion = getattr(self, "_conversacion", "web")
        memoria = "\n\n".join(x for x in (self.memoria.para_el_cerebro(), _leer_mente(mente, mensaje, conversacion)) if x)
        mensajes = llm.armar_mensajes(self._historial, mensaje, contexto_extra, imagenes, memoria=memoria)
        respuesta: list[str] = []
        for evento in self._pensar(mensajes, mensaje, imagenes, modelo):
            if evento["tipo"] == "texto":
                respuesta.append(evento["delta"])
            yield evento
        if mente is not None and respuesta:
            try:
                if "lección" in mente.despues_del_turno(mensaje, "".join(respuesta), conversacion, "platica"):
                    yield {"tipo": "aviso", "titulo": "Mente", "texto": "Anoté tu indicación para hacerlo así de ahora en adelante (/lecciones)."}
            except Exception:  # noqa: BLE001 (la mente nunca tumba una respuesta)
                pass

    def _pensar(self, mensajes: list[dict], mensaje: str, imagenes: list[str] | None, modelo: str | None) -> Iterator[dict]:
        """La nube si está activa (OpenRouter); si no se puede, el modelo de la PC."""
        if self.nube.activa():
            try:
                texto, quien, avisos = self.nube.conversar(mensajes, rapido=es_platica(mensaje) and not imagenes)
                for aviso in avisos:
                    yield {"tipo": "aviso", "titulo": "Nube", "texto": aviso}
                yield {"tipo": "texto", "delta": texto}
                return
            except ErrorPrivacidad as e:   # contraseñas, tarjetas, CURP…: nunca salen a internet
                if not self.nube.permite_local():
                    yield {"tipo": "texto", "delta": f"{e} No lo mando a internet. Si quieres que lo conteste el modelo de "
                                                     "tu PC (usa RAM y CPU mientras responde), activa el respaldo: /nube respaldo si"}
                    return
                yield {"tipo": "aviso", "titulo": "Privacidad", "texto": f"{e} Lo contesta el modelo de tu PC."}
            except Exception as e:  # noqa: BLE001 (sin internet, sin cuota o token vencido)
                if not self.nube.permite_local():   # sin permiso, la laptop no carga el modelo: se avisa y ya
                    yield {"tipo": "texto", "delta": f"La nube no pudo contestar ahora: {e}\n\nNo usé el modelo de tu PC para no "
                                                     "gastar tu RAM ni tu CPU. Opciones: esperar a que se reinicien las consultas "
                                                     "gratis (18:00, hora del centro de México), agregar Groq o Gemini (/nube) "
                                                     "o activar el respaldo local: /nube respaldo si"}
                    return
                yield {"tipo": "aviso", "titulo": "Nube", "texto": f"La nube no respondió ({e}). Contesta el modelo de tu PC."}
        try:
            # se elige en cada pregunta según la RAM libre de ese momento (el de arranque puede ya no caber)
            for trozo in llm.conversar(modelo or llm.disponible() or self.modelo_llm, self._historial, mensaje,
                                       mensajes=mensajes):
                yield {"tipo": "texto", "delta": trozo}
        except Exception as e:  # noqa: BLE001 (Ollama cerrado o modelo sin descargar)
            yield {"tipo": "error", "mensaje": f"Mi cerebro conversacional no respondió ({e}). ¿Está abierto Ollama?"}

    def _contexto_enciclopedia(self, mensaje: str, tema_anterior: str | None) -> tuple[str, dict | None]:
        """Busca en la Wikipedia propia y arma el contexto que leerá el cerebro."""
        nube = getattr(self, "nube", None)
        if es_platica(mensaje) or (nube is not None and nube.activa()):
            return "", None   # con la nube no hace falta: sabe más que la copia local y no gasta 1.5 GB de RAM
        if self.buscador is None:
            return "", None   # «hola, ¿cómo estás?» no se busca: traía artículos sin relación (una película llamada «Hola»)
        r = responder(mensaje, self.buscador, tema_anterior)
        trozos = []
        if r.confianza >= CONFIANZA_ENCICLOPEDIA and r.titulo:
            trozos.append(f"[{r.titulo}] {r.texto}")
        for res in self.buscador.buscar(mensaje, k=4, tema=r.tema):
            trozos.append(f"[{res.titulo}] {res.texto}")
        if not trozos:
            return "", None
        texto = "CONTEXTO DE MI ENCICLOPEDIA (Wikipedia en español, 2023):\n" + "\n\n".join(dict.fromkeys(trozos))
        fuentes = {"tipo": "fuentes", "fuente": {"titulo": r.titulo, "url": r.url} if r.url and r.confianza >= CONFIANZA_ENCICLOPEDIA else None,
                   "relacionados": r.relacionados, "confianza": None, "tema": r.tema}
        return texto, fuentes

    def _decidir(self, mensaje, n, tema_anterior, adjuntos, contexto) -> Iterator[dict]:
        ultima_img = contexto.get("ultima_imagen") if archivos.ruta_de(contexto.get("ultima_imagen") or "") else None
        ultimo_archivo = contexto.get("ultimo_archivo") if archivos.ruta_de(contexto.get("ultimo_archivo") or "") else None
        if not adjuntos and (rm := self.memoria.comando(mensaje)) is not None:
            yield {"tipo": "modo", "modo": "memoria"}
            yield {"tipo": "texto", "delta": rm.texto}
            self._espejo_memoria(mensaje, rm.accion)
            self.estado["memoria"] = f"{len(self.memoria.recuerdos)} recuerdos" if self.memoria.activa else "desactivada"
        elif adjuntos:
            for id_ in adjuntos:
                yield from self._adjunto(id_, mensaje, n)
        elif OTRA_VERSION.search(n) and contexto.get("ultima_generacion"):
            yield from self._generar_imagen(str(contexto["ultima_generacion"])[:500])
        elif PIDE_OFFICE.search(n) and not FORMATO_MI_IA.search(n) and self._usar_v7():
            yield from self.asistente.conversar(mensaje, self._conversacion)
        elif PIDE_MEDIO.search(n) and self._usar_v7():
            # video, audio y música: el pintor de imágenes no los hace («música de fondo» no es «pinta un fondo»)
            yield from self.asistente.conversar(mensaje, self._conversacion)
        elif self._al_experto(n):
            # con la nube activa, documentos, carteles y piezas de diseño los hace el asistente experto: investiga, usa sus
            # herramientas (oficina, estudio, Python), guarda donde se pidió y comprueba; la plantilla local es solo sin nube
            yield from self.asistente.conversar(mensaje, self._conversacion)
        elif pide_documento(n):
            yield from self._crear_archivo(mensaje, n, tema_anterior)
        elif PIDE_IMAGEN.search(n):
            yield from self._generar_imagen(mensaje)
        elif ultima_img and VERBO_EDITAR.search(n) and self._ops(mensaje):
            yield from self._editar(ultima_img, mensaje)
        elif ultima_img and PIDE_ANALISIS.search(n) and re.search(r"imagen|foto|esto|ves|hay|colores", n):
            yield from self._ver(ultima_img, mensaje)
        elif ultimo_archivo and (PIDE_RESUMEN.search(n) or re.search(r"\b(el|del|en el) (archivo|documento|pdf|texto)\b", n)):
            yield from self._leer_archivo(ultimo_archivo, mensaje, n, mostrar=False)
        elif (r := razonar(mensaje)) is not None and (r.tipo != "error" or not self.modelo_llm):
            yield {"tipo": "modo", "modo": "razonamiento"}
            yield {"tipo": "pasos", "titulo": f"Razonamiento ({r.tipo})", "pasos": r.pasos}
            yield {"tipo": "texto", "delta": r.resultado}
            if self.modelo_llm and len(mensaje.split()) > 6:  # problema con enunciado: lo explica con naturalidad
                yield {"tipo": "texto", "delta": "\n\n"}
                datos = f"RESULTADO DE MI MOTOR DE RAZONAMIENTO (exacto, úsalo):\n{r.resultado}\nPasos: " + " | ".join(r.pasos)
                yield from (e for e in self._llm(mensaje + "\n(Explica el resultado brevemente.)", datos) if e["tipo"] != "modo")
        elif self.modelo_llm:
            yield from self._conversar_llm(mensaje, n, tema_anterior)
        else:
            yield from self._conversar(mensaje, tema_anterior)

    def _al_experto(self, n: str) -> bool:
        pide = pide_documento(n) or bool(PIDE_DISENO.search(n)) or bool(PIDE_IMAGEN.search(n) and PIDE_DISENO.search(n))
        nube = getattr(self, "nube", None)
        return bool(pide and nube is not None and nube.activa() and self._usar_v7())

    def _usar_v7(self) -> bool:
        if not config.USAR_V7:
            return False
        listo = self.asistente.disponible()
        self.estado["asistente"] = self.asistente.estado()
        return listo

    @staticmethod
    def _datos_actuales(mensaje: str) -> bool:
        """Precios, noticias, «hoy», «actual»…: la Wikipedia de 2023 no sirve; eso lo busca el asistente en internet."""
        try:
            from modo_pro.areas.investigacion import necesita_datos_actuales
        except ImportError:
            return False
        return necesita_datos_actuales(mensaje)

    def _espejo_memoria(self, mensaje: str, accion: str) -> None:
        """Lo que se pide recordar u olvidar en lenguaje natural también llega a la memoria del asistente v7,
        para que las dos memorias digan lo mismo. Nunca tumba la respuesta."""
        if accion not in ("recordar", "olvidar") or not config.USAR_V7 or not self.asistente.disponible():
            return
        try:
            memoria_v7 = self.asistente.asistente().memoria
            if accion == "recordar" and (m := RE_RECORDAR.match(mensaje)):
                texto = m.group("texto").strip(" .,;:¡!¿?")
                tipo = "preferencia" if re.search(r"\b(prefiero|me gusta que|respondeme|h[aá]blame|trat[aá]me)\b", texto, re.I) else "dato"
                memoria_v7.recordar(texto, tipo=tipo)
            elif accion == "olvidar" and (m := RE_OLVIDAR.match(mensaje)):
                consulta = m.group("texto").strip(" .,;:¡!¿?")
                if RE_TODO.match(normalizar(consulta)):
                    memoria_v7.hechos = []
                    memoria_v7.guardar()
                elif not re.fullmatch(r"(?:el|la|lo)?\s*\d+", consulta):   # «olvida el 2» es un número de la lista de Mi IA
                    memoria_v7.olvidar(consulta)
        except Exception:  # noqa: BLE001
            pass

    def _conversar_llm(self, mensaje, n, tema_anterior) -> Iterator[dict]:
        from .lector import tipo_pregunta
        es_pregunta = tipo_pregunta(mensaje) != "otra" or "?" in mensaje or re.search(r"\b(explica|hablame|cuentame|define)\b", n)
        pide_codigo = PIDE_CODIGO.search(n)
        contexto_extra, fuentes = ("", None)
        if es_pregunta and not pide_codigo and not self._datos_actuales(mensaje):
            contexto_extra, fuentes = self._contexto_enciclopedia(mensaje, tema_anterior)
        evidencia = bool(fuentes and fuentes.get("fuente"))   # el lector encontró el artículo con confianza
        if not evidencia and self._usar_v7():
            # Sin evidencia clara en la enciclopedia (o es trabajo, código o algo actual): el asistente experto
            yield from self.asistente.conversar(mensaje, self._conversacion)
            return
        if fuentes:
            yield {"tipo": "pasos", "titulo": "Cómo lo pensé", "pasos": [
                "Busqué en mi enciclopedia (5 millones de fragmentos) lo relacionado con tu pregunta.",
                f"Le pasé {contexto_extra.count('[')} fragmentos a mi cerebro para que redacte la respuesta con esos datos."]}
        yield from self._llm(mensaje, contexto_extra)
        if fuentes:
            yield fuentes

    def _conversar(self, mensaje, tema_anterior) -> Iterator[dict]:
        intencion = self.clasificar(mensaje)
        if intencion in CHARLA:
            yield {"tipo": "modo", "modo": "charla"}
            yield {"tipo": "texto", "delta": random.choice(self.respuestas.get(intencion) or ["🙂"])}
        elif intencion == "generar":
            yield from self._generar(mensaje)
        else:
            yield from self._preguntar(mensaje, tema_anterior)

    # ------------------------------------------------------------------ imágenes
    @staticmethod
    def _ops(mensaje: str) -> list:
        from .imagenes.editor import interpretar
        return interpretar(mensaje)

    def _guardar_imagen(self, img: np.ndarray, nombre: str, origen: str = "creado") -> dict:
        return archivos.guardar(nombre, _png(img), origen)

    def _generar_imagen(self, descripcion: str) -> Iterator[dict]:
        from .imagenes.generador import generar
        yield {"tipo": "modo", "modo": "imagen"}
        yield {"tipo": "texto", "delta": "Pintando tu imagen capa por capa…"}
        img, pasos = generar(descripcion)
        meta = self._guardar_imagen(img, "imagen-generada.png")
        yield {"tipo": "pasos", "titulo": "Cómo la pinté", "pasos": pasos}
        yield {**meta, "tipo": "imagen", "clase": meta["tipo"], "titulo": descripcion[:80]}
        yield {"tipo": "texto", "delta": "\n\nLista. Puedes pedirme **otra versión**, o editarla: «hazla acuarela», "
                                          "«ponle tono sepia», «gírala 90 grados», «más contraste»…"}
        yield {"tipo": "contexto", "ultima_imagen": meta["id"], "ultima_generacion": descripcion}

    def _editar(self, id_: str, instruccion: str) -> Iterator[dict]:
        from .imagenes.editor import aplicar
        yield {"tipo": "modo", "modo": "imagen"}
        img = abrir_imagen(archivos.ruta_de(id_))
        nueva, pasos = aplicar(img, instruccion)
        if not pasos:
            yield {"tipo": "texto", "delta": "No entendí qué cambio hacerle. Prueba con: blanco y negro, sepia, más brillo, "
                                              "contraste, desenfocar, bordes, pixelar, caricatura, lápiz, girar 90 grados, "
                                              "espejo, tinte azul, recortar o 800x600."}
            return
        meta = self._guardar_imagen(nueva, "imagen-editada.png")
        yield {"tipo": "pasos", "titulo": "Filtros aplicados (en orden)", "pasos": pasos}
        yield {**meta, "tipo": "imagen", "clase": meta["tipo"], "titulo": "Editada: " + ", ".join(pasos).lower(), "antes": f"/archivos/{id_}"}
        yield {"tipo": "texto", "delta": f"Hecho: {', '.join(pasos).lower()}. Puedes seguir editándola o descargarla."}
        yield {"tipo": "contexto", "ultima_imagen": meta["id"]}

    def _ver(self, id_: str, pregunta: str = "") -> Iterator[dict]:
        import base64
        from .imagenes.analisis import analizar
        self.recargar_ojos()
        yield {"tipo": "modo", "modo": "vision"}
        img = abrir_imagen(archivos.ruta_de(id_))
        inf = analizar(img, self.ojos)
        vision_llm = self._modelo_vision()
        if vision_llm:
            inf.pasos.append(f"Miré la foto con mi cerebro visual ({vision_llm}) y le pasé mis medidas de color y luz.")
        yield {"tipo": "pasos", "titulo": "Cómo la miré", "pasos": inf.pasos}
        if vision_llm:
            from PIL import Image
            buf = io.BytesIO()
            peq = Image.fromarray((img * 255).astype(np.uint8))
            peq.thumbnail((1024, 1024))
            peq.save(buf, format="JPEG", quality=90)
            datos = f"MEDIDAS DE MI ANÁLISIS PROPIO: {inf.descripcion}"
            pedido = pregunta or "Describe esta imagen con detalle: qué se ve, objetos, personas, texto visible, colores, estilo y ambiente."
            yield from (e for e in self._llm(pedido, datos, imagenes=[base64.b64encode(buf.getvalue()).decode()],
                                             modelo=vision_llm) if e["tipo"] != "modo")
        else:
            yield {"tipo": "texto", "delta": inf.descripcion}
        yield {"tipo": "vista", "nombre": "Análisis de la imagen", "vista": {
            "tipo": "analisis", "url": f"/archivos/{id_}", "colores": inf.colores, "datos": inf.datos,
            "objetos": [{"nombre": o, "probabilidad": round(p, 3)} for o, p in inf.objetos]}}
        yield {"tipo": "contexto", "ultima_imagen": id_}

    @staticmethod
    def _modelo_vision() -> str | None:
        try:
            with llm._peticion("/api/tags") as r:
                import json
                nombres = [m["name"] for m in json.load(r).get("models", [])]
        except Exception:  # noqa: BLE001
            return None
        vision = [m for m in config.MODELOS_VISION_LLM if m in nombres]
        try:
            with llm._peticion("/api/ps") as r:
                cargados = [m["name"] for m in json.load(r).get("models", [])]
        except Exception:  # noqa: BLE001
            cargados = []
        ram = llm._ram_libre_gb()
        for m in vision:  # el primero que quepa en la RAM libre; si ninguno cabe, el más chico
            if m in cargados or ram is None or ram >= llm._ram_que_pide(m):
                return m
        return min(vision, key=llm._ram_que_pide) if vision else None

    # ------------------------------------------------------------------ archivos
    def _adjunto(self, id_: str, mensaje: str, n: str) -> Iterator[dict]:
        if archivos.tipo_de(archivos.ruta_de(id_).suffix) == "imagen":
            if mensaje and VERBO_EDITAR.search(n) and self._ops(mensaje):
                yield from self._editar(id_, mensaje)
            else:
                yield from self._ver(id_, mensaje)
        else:
            yield from self._leer_archivo(id_, mensaje, n, mostrar=True)

    def _leer_archivo(self, id_: str, mensaje: str, n: str, mostrar: bool) -> Iterator[dict]:
        from .resumen import resumir
        yield {"tipo": "modo", "modo": "archivo"}
        try:
            c = archivos.abrir(id_)
        except Exception as e:  # noqa: BLE001 (archivo dañado o formato raro)
            yield {"tipo": "texto", "delta": f"No pude abrir el archivo: {e}"}
            return
        pasos = [f"Abrí «{c.nombre}» ({c.tipo})."] + [f"{k}: {v}" for k, v in c.datos.items() if k not in {"columnas", "grafica"}]
        if mostrar:
            yield {"tipo": "vista", "nombre": c.nombre, "vista": c.vista, "datos": c.datos}
        if c.datos.get("aviso"):
            yield {"tipo": "texto", "delta": c.datos["aviso"]}
        elif self.modelo_llm and c.texto:
            limite = config.LLM_CONTEXTO * 2  # ~2 caracteres por token: deja espacio para la respuesta
            extra = "\n\n".join(self._describir_tabla(c).splitlines()) if c.tipo == "tabla" else ""
            texto = c.texto if len(c.texto) <= limite else c.texto[:limite // 2] + "\n[…]\n" + c.texto[-limite // 2:]
            if len(c.texto) > limite:
                pasos.append("El archivo es muy largo para leerlo entero de una vez: leí el principio y el final.")
            pasos.append("Le pasé el contenido a mi cerebro para que responda lo que pediste.")
            pedido = mensaje or "Resume este archivo: de qué trata, ideas principales y datos importantes."
            yield from (e for e in self._llm(pedido, f"CONTENIDO DEL ARCHIVO «{c.nombre}»:\n{extra}\n{texto}") if e["tipo"] != "modo")
        elif c.tipo == "tabla":
            yield {"tipo": "texto", "delta": self._describir_tabla(c)}
        elif mensaje and not PIDE_RESUMEN.search(n):
            frases = self._buscar_en_texto(c.texto, mensaje)
            pasos.append("Busqué en el archivo las oraciones que más se parecen a tu pregunta.")
            yield {"tipo": "texto", "delta": ("Esto es lo que dice el archivo sobre eso:\n\n" + "\n\n".join(f"> {f}" for f in frases))
                   if frases else "No encontré nada sobre eso dentro del archivo."}
        else:
            claves, info = resumir(c.texto)
            pasos.append(f"Resumí con TextRank: {info.get('oraciones', 0)} oraciones → {len(claves)} ideas principales.")
            if claves:
                texto = f"**Resumen de «{c.nombre}»:**\n\n" + "\n".join(f"- {f}" for f in claves)
                if info.get("palabras_clave"):
                    texto += "\n\n**Palabras clave:** " + ", ".join(info["palabras_clave"])
            else:
                texto = f"Abrí «{c.nombre}». Es corto o no tiene oraciones para resumir; lo ves completo en el visor."
            yield {"tipo": "texto", "delta": texto}
        yield {"tipo": "pasos", "titulo": "Cómo leí el archivo", "pasos": pasos}
        yield {"tipo": "contexto", "ultimo_archivo": id_}

    @staticmethod
    def _describir_tabla(c) -> str:
        d = c.datos
        partes = [f"La tabla tiene **{d['filas']} filas** y **{len(d['columnas'])} columnas**: {', '.join(d['columnas'][:12])}."]
        for r in c.vista.get("resumen", [])[:6]:
            partes.append(f"- **{r['columna']}**: media {r['media']}, mínimo {r['mínimo']}, máximo {r['máximo']}, suma {r['suma']}")
        if d.get("vacios"):
            partes.append(f"Hay {d['vacios']} celdas vacías.")
        if c.vista.get("grafica"):
            partes.append("Te dibujé una gráfica de las columnas numéricas en el visor.")
        return "\n".join(partes)

    @staticmethod
    def _buscar_en_texto(texto: str, pregunta: str, k: int = 3) -> list[str]:
        buscados = set(terminos(pregunta))
        if not buscados:
            return []
        puntuadas = []
        for i, f in enumerate(oraciones(" ".join(texto.split()))):
            comunes = buscados & set(terminos(f))
            if comunes:
                puntuadas.append((len(comunes) / len(buscados) - i * 1e-6, f))
        return [f for _, f in sorted(puntuadas, reverse=True)[:k]]

    def _crear_diseno(self, mensaje: str, n: str, tema: str) -> Iterator[dict]:
        """Pieza con diseño profesional (informe, póster, presentación, infografía) en PDF, PNG o HTML."""
        from . import diseno
        from .redactor import contenido
        formato = "png" if re.search(r"\bpng\b|imagen|foto", n) else "html" if re.search(r"html|pagina web", n) else "pdf"
        try:
            c = contenido(tema, self.buscador)
        except LookupError as e:
            yield {"tipo": "texto", "delta": str(e)}
            return
        pieza, paleta, razones = diseno.elegir(mensaje, c["titulo"])
        pasos = c["pasos"] + razones
        yield {"tipo": "pasos", "titulo": "Cómo lo diseñé", "pasos": pasos}
        yield {"tipo": "texto", "delta": f"Diseñando tu {pieza} sobre **{c['titulo']}**…"}
        doc = diseno.maquetar(c, pieza, paleta, semilla=random.randint(0, 9999))
        try:
            datos = diseno.exportar(doc, formato, pieza)
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            yield {"tipo": "texto", "delta": f"\n\nNo pude exportar a {formato.upper()} ({e}); te lo dejo en HTML."}
            formato, datos = "html", doc.encode()
        base = re.sub(r"[^\w\- ]+", "", c["titulo"]).strip().replace(" ", "-") or "diseno"
        meta = archivos.guardar(f"{base}-{pieza}.{formato}", datos, "creado")
        vista_png = meta if formato == "png" else archivos.guardar(f"{base}-{pieza}-vista.png", diseno.exportar(doc, "png", pieza), "creado") \
            if diseno.EDGE else None
        yield {"tipo": "texto", "delta": f"\n\nListo: **{meta['nombre']}** con paleta «{paleta}». Puedes pedirme otra pieza "
                                          "(póster, presentación, infografía) u otra paleta (elegante, neón, naturaleza, "
                                          "corporativo, cálido, océano, minimalista)."}
        if vista_png:
            yield {**vista_png, "tipo": "imagen", "clase": "imagen", "titulo": f"Vista previa: {pieza}"}
        yield {**meta, "tipo": "archivo", "clase": meta["tipo"]}

    def _crear_archivo(self, mensaje: str, n: str, tema_anterior: str | None) -> Iterator[dict]:
        from .redactor import informe
        yield {"tipo": "modo", "modo": "archivo"}
        formato = next((f for f, p in FORMATOS if re.search(p, n)), "docx")
        literal = CONTENIDO_LITERAL.search(mensaje)
        m = TEMA_ARCHIVO.search(mensaje)
        quiere_diseno = re.search(r"poster|cartel|presentacion|diapositiva|infografia|diseno|diseño|flyer|\bpng\b", n) or formato in {"pdf", "html"}
        if not literal and quiere_diseno and self.buscador is not None and (m or tema_anterior):
            yield from self._crear_diseno(mensaje, n, (m.group(1).strip() if m else tema_anterior))
            return
        if literal:
            texto = literal.group(1).strip()
            titulo = "documento"
            md, pasos = texto, ["Escribí exactamente el contenido que me diste."]
        else:
            tema = (m.group(1).strip() if m else None) or tema_anterior
            if not tema:
                yield {"tipo": "texto", "delta": "¿Sobre qué tema quieres el documento? Por ejemplo: «crea un informe en PDF sobre los volcanes»."}
                return
            if self.buscador is None:
                yield {"tipo": "texto", "delta": "Mi buscador no está listo, así que no tengo de dónde sacar el contenido."}
                return
            try:
                md, _, pasos = informe(tema, self.buscador)
            except LookupError as e:
                yield {"tipo": "texto", "delta": str(e)}
                return
            titulo = md.splitlines()[0].lstrip("# ").strip()
        meta = archivos.crear(titulo, md, formato)
        pasos.append(f"Lo exporté como .{formato} ({meta['bytes'] / 1024:.1f} KB).")
        yield {"tipo": "pasos", "titulo": "Cómo lo escribí", "pasos": pasos}
        yield {"tipo": "texto", "delta": f"Listo: **{meta['nombre']}**. Aquí tienes la vista previa y el botón para descargarlo."}
        yield {**meta, "tipo": "archivo", "clase": meta["tipo"]}
        yield {"tipo": "vista", "nombre": meta["nombre"], "vista": {"tipo": "documento", "contenido": md, "url": meta["url"]}}

    # ------------------------------------------------------------------ preguntas y texto
    def _preguntar(self, mensaje: str, tema_anterior: str | None) -> Iterator[dict]:
        yield {"tipo": "modo", "modo": "wikipedia"}
        if self.buscador is None:
            yield {"tipo": "texto", "delta": "Mi buscador todavía no está listo: falta ejecutar `python scripts/indexar.py`."}
            return
        r = responder(mensaje, self.buscador, tema_anterior)
        if r.pasos:
            yield {"tipo": "pasos", "titulo": "Cómo encontré la respuesta", "pasos": r.pasos}
        yield {"tipo": "texto", "delta": r.texto}
        yield {"tipo": "fuentes", "fuente": {"titulo": r.titulo, "url": r.url} if r.url else None,
               "relacionados": r.relacionados, "confianza": r.confianza, "tema": r.tema}

    def _semilla(self, mensaje: str) -> tuple[str, dict | None]:
        """Comienzo del texto: un dato real del tema (de la Wikipedia) para que el GPT siga desde ahí."""
        m = TEMA_GENERAR.search(mensaje)
        tema = (m.group(1) if m else extraer_tema(mensaje)) or ""
        if tema and self.buscador is not None:
            resultados = self.buscador.buscar(tema, k=1, tema=tema)
            if resultados:
                r = resultados[0]
                return oraciones(r.texto)[0], {"titulo": r.titulo, "url": r.url}
        if tema:
            return tema[:1].upper() + tema[1:], None
        return "Había una vez", None

    def _generar(self, mensaje: str) -> Iterator[dict]:
        yield {"tipo": "modo", "modo": "gpt"}
        if self.gpt is None:
            yield {"tipo": "texto", "delta": "Mi cerebro GPT aún se está entrenando. Mientras tanto puedo responder preguntas, "
                                              "calcular, crear imágenes y documentos."}
            return
        import torch
        semilla, fuente = self._semilla(mensaje)
        yield {"tipo": "texto", "delta": semilla}
        ids = torch.tensor([self.bpe.codificar(semilla)], dtype=torch.long)
        texto = ""
        with self._candado:  # una generación a la vez: usa todos los núcleos
            for i, tok in enumerate(self.gpt.generar(ids, TOKENS_A_GENERAR, temperatura=0.75)):
                pieza = self.bpe.decodificar([tok])
                texto += pieza
                if texto.count("\n\n") >= 4:  # termina al completar varios párrafos
                    yield {"tipo": "texto", "delta": pieza}
                    break
                yield {"tipo": "texto", "delta": pieza}
        yield {"tipo": "fuentes", "fuente": fuente, "relacionados": [], "confianza": None, "tema": None,
               "aviso": "Texto escrito por mi cerebro GPT: puede contener errores. La primera oración es un dato real."}


def _leer_mente(mente, mensaje: str, conversacion: str) -> str:
    """El bloque «Lo que recuerdo» de la mente (lecciones, pendientes, trabajo en curso) o vacío si no hay mente."""
    if mente is None:
        return ""
    try:
        return mente.para_el_modelo(mente.recordar(mensaje, conversacion), presupuesto=450)
    except Exception:  # noqa: BLE001 (la mente nunca tumba una respuesta)
        return ""
