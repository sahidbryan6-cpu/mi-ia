"""El asistente: lo que pasa con cada mensaje, de principio a fin. Es el "cerebro" nuevo de Mi IA.

Orden de decisiones (cada una se explica en la Parte 50 del prompt):
 1. Comandos con "/" (memoria, habilidades, llave, caja, tareas programadas y los del modo profesional).
 2. ¿Hay que preguntar algo antes? (preguntar.py: solo si falta un dato que cambia todo y equivocarse cuesta).
 3. Filtro de imágenes realistas (personas reales, contenido sexual o con menores: nunca).
 4. Proyectos de programación de varios pasos → se ofrece el modo profesional (planear, hacer, verificar, informar).
 5. Habilidad: se elige la receta que aplica y se carga solo lo que cabe.
 6. Modelo: rápido, general, código, visión o la nube (con permiso, sin datos privados y si queda cuota).
 7. Manual + datos de sesión + memoria + habilidad → mensaje de sistema; la conversación se resume si no cabe.
 8. Bucle de herramientas nativas con permisos, respuesta en streaming.
 9. Segundo par de ojos para las entregas (archivos o respuestas largas de trabajo) y una ronda de corrección.
10. Se guarda la conversación.
"""
from __future__ import annotations

import contextlib

import os
import re
import threading
import time
from types import SimpleNamespace
from pathlib import Path
from typing import Callable

from .areas import detectar_area
from .areas.imagen_realista import revisar_pedido
from .areas.investigacion import necesita_datos_actuales
from .habilidades.cargador import CARPETAS_INCLUIDAS, Biblioteca
from .herramientas.archivos import Archivos
from .herramientas.comandos import Comandos
from .herramientas_ia import Entorno, crear_caja, herramientas_para
from .integracion import AYUDA, atender, es_tarea_larga
from .metodo.proyecto_largo import merece_proyecto_largo, ruta_pedida
from .lector_web import Buscador
from .manual import construir_sistema
from .memoria.personal import MemoriaPersonal
from .motor.conversacion import Conversacion, resumidor
from .motor.enrutador import Eleccion, Enrutador
from .motor.herramientas import CajaHerramientas, agente
from .motor.nube import ClienteGitHubModels, CuotaDiaria, ErrorNube
from .motor.ollama import ErrorMotor, MotorOllama
from .nucleo.bitacora import corto
from .nucleo.config import Config
from .nucleo.permisos import Politica, Riesgo, Solicitud
from .nucleo.vigilante import ram_libre_gb
from .preguntar import decidir
from .programador import Programador
from .revisor import hechos_en_disco, revisar_entrega, sin_contradicciones, tipo_de_entrega
from .sesion import datos_de_sesion
from .aprender.ajuste_fino import Aprobados
from .metodo import especialistas as especialistas_mod
from .metodo.cola import ColaTrabajos
from .metodo.informe import armar as armar_informe
from .metodo.metricas import Metricas, Registro
from .metodo.plan import crear_plan
from .metodo.proyecto import MemoriaProyecto
from .metodo.terminado import comprobar, extraer_criterios, para_corregir, para_el_modelo as criterios_para_el_modelo
from .metodo.triaje import Carril, clasificar
from .mente import Mente
from .mente.mente import resumidor as resumidor_mente

AYUDA_V6 = """Comandos del asistente:
  /recuerda <dato>             guarda algo en tu memoria (por ejemplo: /recuerda prefiero respuestas cortas)
  /olvida <dato>               borra de la memoria lo que coincida
  /memoria                     muestra todo lo que sé de ti
  /indexa [carpeta]            prepara la búsqueda por significado en tus apuntes y proyectos
  /habilidades                 lista las habilidades instaladas
  /habilidad instalar <ruta>   instala una habilidad (carpeta, .zip o .skill)
  /habilidad quitar <nombre>   quita una habilidad que instalaste
  /programadas                 tareas que hago solo a cierta hora
  /quitar_programada <nombre>  borra una tarea programada
  /nube                        cuántas consultas a modelos grandes quedan hoy
  /llave                       estado del acceso remoto (servidor, túnel, Ollama)
  /llave token [remoto|local]  crea un token nuevo (solo desde la PC)
  /llave pin <4-8 números>     cambia el PIN de acciones peligrosas (solo desde la PC)
  /llave respaldo <frase>      respaldo de la llave de cifrado (solo desde la PC; guárdalo fuera de la PC)
  /llave importar <respaldo> <frase>   en una PC nueva: usa la llave del respaldo para abrir tu caja
  /caja guardar | restaurar | estado   tus datos cifrados en la carpeta de la caja

Forma de trabajar (versión 7):
  /proyecto                    muestra la memoria del proyecto de esta carpeta (MIIA.md)
  /proyecto crear <de qué trata>   crea MIIA.md: qué es, reglas, decisiones, estado y pendientes
  /proyecto <sección> <texto>  agrega una línea (por ejemplo: /proyecto reglas los documentos van en Arial)
  /proyecto largo <pedido>     proyecto grande por fases: diseño, pasos comprobados uno por uno e informe
  /proyecto continuar [id]     sigue un proyecto largo en pausa (por ejemplo, cuando se acabaron las consultas)
  /proyecto lista | plan [id]  tus proyectos largos y el avance de cada paso
  /cola                        trabajos largos en segundo plano (te aviso al terminar)
  /cola agregar <pedido>       manda un pedido largo a la cola
  /cola cancelar <id>          cancela un trabajo en espera
  /metricas [tablero]          cómo voy: tiempos, herramientas, errores, criterios cumplidos (tablero = página HTML)
  /aprobar [nota]              guarda la última respuesta como ejemplo de trabajo bien hecho (para el ajuste fino)
  /ajuste [exportar]           cuántos ejemplos hay y, con exportar, crea train.jsonl y val.jsonl para Colab
  /examen [categoría|id]       corre el examen de 50 tareas con el modelo actual y lo compara con la vez anterior

Nube de GitHub (versión 8):
  /nube [estado]               motor, RAM que usa Mi IA, modelos y consultas que quedan hoy
  /nube modelos                cadenas de modelos por papel y cuántas consultas gratis suman al día
  /nube conectar               crea tu repositorio público (código) y el privado (datos cifrados) y activa la nube
  /nube publicar               sube el código y las habilidades al repositorio público (con guardia de privacidad)
  /nube guardar | restaurar    tus datos cifrados en el repositorio privado
  /nube habilidades            baja las habilidades del repositorio público
  /nube pruebas                corre las pruebas de Mi IA en GitHub Actions
  /nube respaldo si|no         usar Ollama solo si se acaban las consultas del día

Mente (versión 9):
  /mente                       qué recuerdo: trabajo en curso, recuerdos, lecciones y pendientes
  /recuerdas <tema>            lo que pasó las veces que hablamos de ese tema
  /lecciones                   lo que me corregiste o pediste para siempre
  /pendientes                  lo que quedó sin hacer · /pendiente hecho <n> para cerrarlo
  /mente olvida <texto>        borra de mi mente todo lo que tenga ese texto
  /mente limpiar               quita lecciones falsas o demasiado concretas y pendientes vencidos
"""

RETENER_EMBEDDINGS = "30s"     # modo nube: cuánto se queda cargado en la PC el modelo de búsqueda por significado
CANDIDATOS = {"general": ["qwen3.5:9b", "qwen3.5:4b", "qwen2.5:7b"], "rapido": ["qwen3.5:2b", "qwen3.5:4b", "qwen2.5:3b"],
              "codigo": ["qwen2.5-coder:7b", "qwen3.5:9b"], "intermedio": ["qwen3.5:4b"], "vision": ["qwen3.5:9b", "qwen3.5:4b", "gemma3:4b"]}
IMAGEN_EN_TEXTO = re.compile(r"[\w\\/:.-]+\.(png|jpe?g|webp|bmp|gif)\b", re.I)


def _primero(instalados: list[str], preferido: str, candidatos: list[str]) -> str:
    def hay(n):
        return n in instalados or (":" not in n and any(m.split(":")[0] == n for m in instalados))
    for n in [preferido] + candidatos:
        if n and hay(n):
            return n
    return preferido


UMBRAL_AHORRO = 15        # con menos consultas gratis que esto en la nube, el asistente trabaja en modo ahorro

# Qué tarea del equipo de IAs corresponde a cada área del pedido (ver EQUIPO en nube/motor.py)
TAREA_DE_AREA = {"programacion": "programar", "datos": "programar", "investigacion": "investigar",
                 "documentos": "redactar", "idiomas": "redactar"}


class Asistente:
    @staticmethod
    def _embeber_en_la_pc(config):
        """Embeddings con Ollama cuando el proveedor de la nube no los da. None si Ollama no está o no tiene el modelo
        (la memoria sigue funcionando, solo sin búsqueda por significado)."""
        # en modo nube la PC solo calcula esto de vez en cuando: el modelo se descarga enseguida y no se queda en la RAM
        local = MotorOllama(config.ollama_url, keep_alive=RETENER_EMBEDDINGS, num_ctx=config.contexto_tokens)
        if config.modelo_embeddings not in local.modelos():
            return None
        return lambda t: local.embeber(config.modelo_embeddings, t)

    def __init__(self, config: Config, motor=None, biblioteca: Biblioteca | None = None, memoria: MemoriaPersonal | None = None,
                 apuntes=None, buscador=None, nube=None, programador=None, carpeta: str | Path | None = None,
                 leer_ram: Callable[[], float | None] | None = None, reloj=None, leer_url=None, instalados: list[str] | None = None):
        self.config = config
        from .nube import proveedores as P
        self.proveedor = P.de_config(config)       # None: todo en tu PC
        quiere_nube = self.proveedor is not None
        # sin llave la nube no puede contestar: se queda en Ollama y /nube explica qué falta (al crear la llave, pasa sola)
        self.en_nube = quiere_nube and (motor is not None or bool(P.llave(self.proveedor)))
        self.nube_sin_token = quiere_nube and not self.en_nube
        if motor is None and self.en_nube:
            from .nube.motor import crear_motor_nube     # el modelo piensa en la nube, nada en tu RAM
            motor = crear_motor_nube(config)
        self.motor = motor or MotorOllama(config.ollama_url, keep_alive=config.keep_alive, num_ctx=config.contexto_tokens,
                                          temperatura=config.temperatura)
        self.carpeta = Path(carpeta or (config.carpetas_permitidas[0] if config.carpetas_permitidas else Path.home())).resolve()
        self.leer_ram = leer_ram or ram_libre_gb
        self.reloj = reloj
        self.leer_url = leer_url
        inst = instalados if instalados is not None else self.motor.modelos()
        if self.en_nube:     # los nombres de modelo son los del catálogo del proveedor
            nombres = {p: P.modelo_para(config, p, self.proveedor) for p in ("general", "rapido", "codigo", "vision", "embeddings")}
        else:
            nombres = {"general": config.modelo_general, "rapido": config.modelo_rapido, "codigo": config.modelo_codigo,
                       "vision": config.modelo_vision, "embeddings": config.modelo_embeddings}
        self.modelo_embeddings = nombres["embeddings"] if nombres["embeddings"] in inst else ""
        embeber = (lambda t: self.motor.embeber(self.modelo_embeddings, t)) if self.modelo_embeddings else None
        if self.en_nube and not self.proveedor.tiene_embeddings:
            embeber = self._embeber_en_la_pc(config)   # OpenRouter no da embeddings gratis: los calcula tu PC
        nube_modelo = config.nube_modelo
        if nube is None:      # consultas sueltas a la nube para lo difícil (solo en modo local)
            ayuda = self.proveedor if self.proveedor and not self.proveedor.retirado else P.OPENROUTER
            nube_modelo = P.modelo_para(SimpleNamespace(nube_general=config.nube_modelo), "general", ayuda)
            nube = ClienteGitHubModels(CuotaDiaria(config.ruta("cuota_nube.json")), proveedor=ayuda)
        self.nube = nube
        self.enrutador = Enrutador(
            inst, general=_primero(inst, nombres["general"], [] if self.en_nube else CANDIDATOS["general"]),
            rapido=_primero(inst, nombres["rapido"], [] if self.en_nube else CANDIDATOS["rapido"]),
            # el intermedio solo existe en local: cubre la RAM cuando el modelo general no cabe
            intermedio="" if self.en_nube else next((m for m in CANDIDATOS["intermedio"] if m in inst), ""),
            codigo=_primero(inst, nombres["codigo"], [] if self.en_nube else CANDIDATOS["codigo"]),
            vision=_primero(inst, nombres["vision"], [] if self.en_nube else CANDIDATOS["vision"]), embeddings=self.modelo_embeddings,
            nube_modelo=nube_modelo, modo_nube="nunca" if self.en_nube else config.nube_modo,
            leer_ram=(lambda: None) if self.en_nube else self.leer_ram,
            capacidades=self.motor.capacidades if hasattr(self.motor, "capacidades") else None,
            nube_disponible=lambda: self.nube.configurado() and self.nube.cuota.restantes(nube_modelo) > 0)
        self.biblioteca = biblioteca or Biblioteca([config.ruta("habilidades")] + CARPETAS_INCLUIDAS)
        self.memoria = memoria or MemoriaPersonal(config.ruta("personal.json"), embeber)
        self.apuntes = apuntes
        self._embeber = embeber
        self.buscador = buscador or Buscador(config.searxng_url)
        self.programador = programador or Programador(config)
        self.conversaciones: dict[str, Conversacion] = {}
        self.metricas = Metricas(config.ruta("metricas.jsonl"))
        self.aprobados = Aprobados(config.ruta("aprendizaje", "aprobados.jsonl"),
                                   [n for n in [config.nombre_usuario] if n] + list(getattr(config, "nombres_privados", []) or []))
        self.cola: ColaTrabajos | None = None
        self.abrir_github = None           # para pruebas: un GitHub de mentira en lugar de urlopen
        self.mente = Mente(Path(config.ruta_datos) / "mente")    # versión 9: memoria de trabajo, recuerdos, lecciones y pendientes
        try:
            self.mente.limpiar()       # lo que las reglas actuales ya no guardarían (lecciones falsas, pendientes vencidos)
        except (OSError, ValueError):
            pass
        self.turno = threading.Lock()

    @classmethod
    def desde_config(cls, config: Config | None = None) -> "Asistente":
        return cls(config or Config.cargar())

    # ------------------------------------------------------------------ conversaciones
    def _conversacion(self, nombre: str) -> Conversacion:
        nombre = re.sub(r"[^\w-]", "_", nombre)[:40] or "principal"
        if nombre not in self.conversaciones:
            self.conversaciones[nombre] = Conversacion.cargar(self.config.ruta("conversaciones", f"{nombre}.json"),
                                                              num_ctx=self.motor.num_ctx)
        return self.conversaciones[nombre]

    def _guardar(self, conv: Conversacion, nombre: str) -> None:
        conv.guardar(self.config.ruta("conversaciones", f"{re.sub(r'[^\w-]', '_', nombre)[:40] or 'principal'}.json"))

    def _simple(self, conv: Conversacion, nombre: str, pregunta: str, respuesta: str, ev) -> str:
        conv.agregar({"role": "user", "content": pregunta})
        conv.agregar({"role": "assistant", "content": respuesta})
        self._guardar(conv, nombre)
        ev("texto", {"t": respuesta})
        return respuesta

    # ------------------------------------------------------------------ principal
    def _tarea(self, tarea: str):
        """Le dice al equipo de IAs qué se está haciendo (planificar, investigar…) para que lo empiece la mejor."""
        para = getattr(self.motor, "para", None)
        return para(tarea) if callable(para) and tarea else contextlib.nullcontext()

    def responder(self, mensaje: str, conversacion: str = "principal", al_evento: Callable[[str, dict], None] | None = None,
                  permitir: Callable[[dict], bool] | None = None, remoto: bool = False, cancelar: Callable[[], bool] | None = None) -> str:
        texto = mensaje.strip()
        tarea = "" if texto.startswith("/") else TAREA_DE_AREA.get(detectar_area(texto), "")
        if tarea == "" and not texto.startswith("/") and necesita_datos_actuales(texto):
            tarea = "investigar"
        with self._tarea(tarea):
            return self._responder(mensaje, conversacion, al_evento, permitir, remoto, cancelar)

    def _responder(self, mensaje: str, conversacion: str = "principal", al_evento: Callable[[str, dict], None] | None = None,
                   permitir: Callable[[dict], bool] | None = None, remoto: bool = False, cancelar: Callable[[], bool] | None = None) -> str:
        ev = al_evento or (lambda tipo, datos: None)
        permitir = permitir or (lambda solicitud: False)   # sin forma de preguntar, la respuesta es NO
        paso_proyecto = getattr(self, "_paso_proyecto", False)     # un paso de /proyecto largo (ya tiene su plan)
        if not paso_proyecto:
            self._permitir_actual, self._cancelar_actual, self._evento_actual = permitir, cancelar, ev

        def preguntar(s: Solicitud) -> bool:
            return bool(permitir({"texto": f"{s.accion}: {s.detalle}", "riesgo": s.riesgo.name, "objetivo": s.objetivo}))

        texto = mensaje.strip()
        conv = self._conversacion(conversacion)
        if not texto.startswith("/"):
            self._ultima_conversacion = conversacion

        # 1. comandos
        if texto.startswith("/"):
            r = self._comando(texto, remoto, preguntar, ev)
            if r is not None:
                return self._simple(conv, conversacion, texto, r, ev)

        # 2. ¿preguntar antes?
        decision = decidir(texto, hay_contexto=bool(conv.mensajes))
        if decision.preguntar and not paso_proyecto:
            return self._simple(conv, conversacion, texto, decision.pregunta, ev)

        area = detectar_area(texto)
        # 3. imágenes realistas
        if area == "imagen":
            rp = revisar_pedido(texto)
            if not rp["permitido"]:
                return self._simple(conv, conversacion, texto, rp["alternativa"] or "No puedo generar esa imagen.", ev)

        # 4. proyectos largos → por fases: diseño, construcción paso a paso con comprobación e informe (con permiso)
        if (not paso_proyecto and es_tarea_larga(texto) and merece_proyecto_largo(texto)
                and area in ("programacion", "diseno", "documentos", "datos")):
            if preguntar(Solicitud("hacerlo como proyecto largo",
                                   "Esto es un proyecto de varios pasos. ¿Lo hago por fases (diseño, construcción paso a paso "
                                   "comprobando cada uno, e informe)? Escribo y corro programas y pruebas solo dentro de la "
                                   "carpeta del proyecto. Gasta varias consultas; si se acaban, pauso y sigo después.",
                                   Riesgo.LECTURA)):
                return self._simple(conv, conversacion, texto, self._proyecto_largo(texto, ev), lambda *a: None)

        # 5. habilidad
        elegidas = self.biblioteca.elegir(texto, k=2)
        habilidad = ""
        if elegidas:
            h0 = elegidas[0][0]
            habilidad = self.biblioteca.instrucciones(h0.nombre, texto, presupuesto_tokens=2500 if self.motor.num_ctx >= 8192 else 1200)
            ev("habilidad", {"nombre": h0.nombre, "texto": f"Uso la habilidad {h0.nombre}"})

        # 5b. forma de trabajar: carril, criterios de terminado y memoria del proyecto
        inicio = time.time()
        carril = clasificar(texto, hay_contexto=bool(conv.mensajes), area=area, habilidades=[h.nombre for h, _ in elegidas])
        if paso_proyecto:          # el plan ya existe y la comprobación es automática: un paso es trabajo normal y enfocado
            carril = Carril("normal", "paso de un proyecto largo", plan=False, revisar="no", max_vueltas=12, criterios=False)
        ev("carril", {"nombre": carril.nombre, "texto": carril.aviso()})
        criterios = extraer_criterios(texto) if carril.nombre != "rapido" else []
        memoria_proyecto = MemoriaProyecto(self.carpeta)
        recuerdo = self.mente.recordar(texto, conversacion)       # pensar con lo que ya sé antes de actuar
        if not recuerdo.vacio:
            ev("mente", {"episodios": len(recuerdo.episodios), "lecciones": len(recuerdo.lecciones), "pendientes": len(recuerdo.pendientes)})

        # 6. modelo
        hay_imagen = bool(IMAGEN_EN_TEXTO.search(texto))
        permitir_nube = self.config.nube_modo != "nunca" and self.nube.configurado()
        trabajo = bool(elegidas) or area not in ("general", "")
        eleccion = self.enrutador.elegir(texto, imagenes=hay_imagen, permitir_nube=permitir_nube, area=area, trabajo=trabajo)
        ev("estado", {"texto": eleccion.motivo})
        if eleccion.nube:
            r = self._nube(texto, conv, eleccion, preguntar, ev)
            if r is not None:
                return self._simple(conv, conversacion, texto, r, lambda *a: None)
            eleccion = Eleccion("general", self.enrutador.general, pensar=True, motivo="sigo con el modelo de tu PC")

        # 7. mensaje de sistema
        nombres = herramientas_para(texto, area, [h.nombre for h, _ in elegidas], hay_imagen)
        extra = ("Esta pregunta trata de algo actual: usa buscar_web y leer_pagina antes de responder, y di la fuente y la fecha."
                 if necesita_datos_actuales(texto) else "")
        plan = None
        ahorro = self._modo_ahorro(ev)
        if carril.nombre == "proyecto" and not ahorro and not paso_proyecto:   # en modo ahorro el plan no gasta una consulta aparte
            with self._tarea("planificar"):
                plan = crear_plan(self.motor, self.enrutador.rapido or eleccion.modelo, texto, criterios_para_el_modelo(criterios),
                                  nombres, al_evento=ev)
            nombres = list(dict.fromkeys(nombres + ["marcar_paso", "delegar"]))
        partes_extra = [extra,
                        memoria_proyecto.para_el_modelo(presupuesto=900 if self.motor.num_ctx >= 8192 else 450) if memoria_proyecto.existe() else "",
                        self.mente.para_el_modelo(recuerdo, presupuesto=700 if self.motor.num_ctx > 8192 else 450),
                        criterios_para_el_modelo(criterios),
                        plan.para_el_modelo() if plan else "",
                        especialistas_mod.roles_para_el_modelo() if plan else ""]
        extra = "\n\n".join(x for x in partes_extra if x)
        sistema = construir_sistema(self.config.nombre_ia, self.config.nombre_usuario or "el usuario",
                                    sesion=datos_de_sesion(self.config.zona, self.carpeta, eleccion.modelo, self.leer_ram, self.reloj, remoto),
                                    memoria=self.memoria.para_el_modelo(texto), catalogo=self.biblioteca.catalogo(),
                                    habilidad=habilidad, herramientas=nombres, supuesto=decision.supuesto, extra=extra)

        # 8. herramientas y conversación
        politica = Politica([str(self.carpeta)] + list(self.config.carpetas_permitidas), preguntar, self.config.permitir_internet_lectura)
        comandos = Comandos(politica)
        self.programador.comandos = comandos
        entorno = Entorno(self.carpeta, Archivos(politica, self.config.ruta("respaldos", "asistente")), comandos, self.motor,
                          self.enrutador.modelo_vision(), self.buscador, self.leer_url, self.biblioteca, self.memoria, self.apuntes,
                          self.programador, self.config.zona, texto, evento=ev)
        entorno.modelo = eleccion.modelo
        entorno.modelo_rapido = self.enrutador.rapido
        entorno.leer_ram = self.leer_ram
        entorno.plan = plan
        todas = crear_caja(entorno)
        caja = CajaHerramientas(todas.max_caracteres).registrar(*[todas.obtener(n) for n in nombres if todas.obtener(n)])

        def permitir_herramienta(h, args) -> bool:
            objetivo = str(entorno.ruta(args["ruta"])) if isinstance(args.get("ruta"), str) else ""
            detalle = ", ".join(f"{k}={corto(str(v), 60)}" for k, v in args.items())
            return politica.decidir(Solicitud(h.nombre, detalle, h.riesgo, objetivo)).permitido

        conv.num_ctx = self.motor.num_ctx
        conv.agregar({"role": "user", "content": texto})
        if conv.compactar(resumidor(self.motor, self.enrutador.rapido or eleccion.modelo), sistema):
            ev("estado", {"texto": "Resumí la parte vieja de la conversación para que quepa en la memoria del modelo."})
        caps = self.motor.capacidades(eleccion.modelo) if hasattr(self.motor, "capacidades") else None
        pensar = eleccion.pensar if (caps and caps.pensar) else None

        entorno.delegar = lambda rol, tarea: especialistas_mod.delegar(
            self.motor, eleccion.modelo, rol, tarea, todas, permitir_herramienta, al_evento=ev, cancelar=cancelar).para_el_principal()

        # se vigila primero la carpeta que pidió el usuario (la de trabajo puede ser todo su perfil y llegar al tope)
        pedida = ruta_pedida(texto)
        vigiladas = list(dict.fromkeys(str(x) for x in ([pedida] if pedida else []) + [entorno.carpeta]))
        antes_del_turno = {k: v for c in vigiladas for k, v in foto_de_carpeta(c).items()}

        def eventos(tipo: str, datos: dict) -> None:
            if tipo == "herramienta":
                ev("herramienta", {"nombre": datos["nombre"], "texto": f"Uso {datos['nombre']}"})
            else:
                ev(tipo, datos)

        try:
            r = agente(self.motor, eleccion.modelo, conv.para_modelo(sistema), caja, permitir_herramienta,
                       max_vueltas=6 if ahorro else max(8, carril.max_vueltas), al_texto=lambda t: ev("texto", {"t": t}), al_evento=eventos,
                       pensar=pensar, cancelar=cancelar)
        except ErrorMotor as e:      # nube sin cuota o sin conexión, dato que nunca sale de la PC, Ollama cerrado…
            return self._simple(conv, conversacion, texto, str(e), ev)
        for aviso in self._avisos_motor():
            ev("estado", {"texto": aviso})
        conv.mensajes = r.mensajes[1:]
        if r.metricas.tokens_entrada:
            conv.calibrar(conv.para_modelo(sistema), r.metricas.tokens_entrada)
        final = r.texto
        usadas = list(r.usadas)
        # lo que crearon los programas (ejecutar_python, comandos) también es entrega: si no, «no hay audio» aunque exista
        sumar_nuevos(entorno.creados, vigiladas, antes_del_turno)

        # 9. ¿quedó terminado? Se mide contra lo que pidió (secciones, páginas, diapositivas, duración…) y se corrige una vez
        resultados = comprobar(criterios, entorno.creados, final) if criterios and r.se_detuvo != "cancelado" else []
        if any(x.cumple is False for x in resultados):
            ev("estado", {"texto": "La entrega no cumple todo lo que pediste; lo corrijo."})
            conv.agregar({"role": "user", "content": para_corregir(resultados)})
            try:
                r2 = agente(self.motor, eleccion.modelo, conv.para_modelo(sistema), caja, permitir_herramienta,
                            max_vueltas=3 if ahorro else 6,
                            al_evento=eventos, pensar=pensar, cancelar=cancelar)
            except ErrorMotor as e:  # se entrega lo hecho; el informe dirá qué criterio no se cumplió
                ev("estado", {"texto": f"No pude hacer la corrección ahora ({corto(str(e), 120)}); entrego lo hecho."})
                r2 = None
            if r2 is not None:
                conv.mensajes = r2.mensajes[1:]
                final, usadas = (r2.texto.strip() or final), usadas + list(r2.usadas)
                ev("reemplazar", {"texto": final})
            sumar_nuevos(entorno.creados, vigiladas, antes_del_turno)
            resultados = comprobar(criterios, entorno.creados, final)

        # 10. segundo par de ojos
        revision = None
        if self.config.revisar_entregas and not ahorro and not paso_proyecto and r.se_detuvo != "cancelado" \
                and self._es_entrega(entorno.creados, final, area):
            final, revision = self._revisar(texto, final, entorno, area, r, eleccion, caja, permitir_herramienta, conv, sistema,
                                            pensar, ev, cancelar)

        # 11. informe de entrega: comprobado / supuse / no pude
        if entorno.creados or resultados or (plan and plan.pasos):
            informe = armar_informe(resultados, usadas, decision.supuesto, revision, plan, r.se_detuvo).texto()
            if informe and informe not in final:
                final = final.rstrip() + "\n\n" + informe
                ev("informe", {"texto": informe})

        # 12. memoria del proyecto (solo si la carpeta tiene MIIA.md y fue trabajo de proyecto)
        if memoria_proyecto.existe() and carril.nombre == "proyecto" and r.se_detuvo != "cancelado":
            try:
                cambios = memoria_proyecto.proponer(self.motor, self.enrutador.rapido or eleccion.modelo, texto, final, entorno.creados)
                rechazados = memoria_proyecto.aplicar(cambios)
                if any(cambios.get(k) for k in ("decisiones", "estado", "pendientes_nuevos", "pendientes_hechos")):
                    ev("estado", {"texto": "Actualicé MIIA.md (decisiones, estado y pendientes del proyecto)."
                                  + (f" No guardé {len(rechazados)} línea(s) con datos secretos." if rechazados else "")})
            except Exception as e:      # la memoria del proyecto nunca tumba una respuesta
                ev("estado", {"texto": f"No pude actualizar MIIA.md: {e}"})

        # 13. la mente aprende del turno: memoria de trabajo, recuerdo, lecciones y pendientes
        if r.se_detuvo != "cancelado" and not paso_proyecto:
            try:
                # el resumen con modelo solo en proyectos (donde la memoria de trabajo más importa); lo demás, reglas simples
                resumir_mente = (resumidor_mente(self.motor, self.enrutador.rapido or eleccion.modelo)
                                 if getattr(self.config, "mente_resumir", True) and carril.nombre == "proyecto" else None)
                aprendido = self.mente.despues_del_turno(texto, final, conversacion, carril.nombre, entorno.creados,
                                                         [x.criterio.texto for x in resultados if x.cumple is False], resumir_mente)
                if "lección" in aprendido:
                    ev("estado", {"texto": "Anoté tu indicación para hacerlo así de ahora en adelante (/lecciones)."})
            except Exception:
                pass        # la mente nunca tumba una respuesta
        self._guardar(conv, conversacion)
        self._medir(inicio, carril, eleccion.modelo, r, usadas, elegidas, revision, resultados, area)
        return final

    def _avisos_motor(self) -> list[str]:
        """Avisos del motor de la nube (cambio de modelo por cuota, recortes por el límite de tokens)."""
        salida = []
        for fuente in (self.motor, getattr(self.motor, "base", None)):
            lista = getattr(fuente, "avisos", None) if fuente is not None else None
            if isinstance(lista, list) and lista:
                salida += lista
                lista.clear()
        return list(dict.fromkeys(salida))

    def _medir(self, inicio, carril, modelo, r, usadas, elegidas, revision, resultados, area) -> None:
        try:
            self.metricas.registrar(Registro(
                fecha=time.strftime("%Y-%m-%d %H:%M:%S"), carril=carril.nombre, modelo=modelo, segundos=round(time.time() - inicio, 2),
                tokens_entrada=r.metricas.tokens_entrada, tokens_salida=r.metricas.tokens_salida,
                tokens_por_segundo=round(r.metricas.tokens_por_segundo, 1), herramientas=[u.nombre for u in usadas],
                errores_herramientas=sum(1 for u in usadas if not u.ok), habilidad=elegidas[0][0].nombre if elegidas else "",
                revision="" if revision is None else ("aprobada" if revision.aprobado else "corregida"),
                criterios_total=len(resultados), criterios_ok=sum(1 for x in resultados if x.cumple), se_detuvo=r.se_detuvo, area=area))
        except Exception:
            pass        # medir nunca debe romper una respuesta

    # ------------------------------------------------------------------ partes
    def _nube(self, texto: str, conv: Conversacion, eleccion: Eleccion, preguntar, ev) -> str | None:
        restantes = self.nube.cuota.restantes(eleccion.modelo)
        ok = self.config.nube_modo == "automatico" or preguntar(Solicitud(
            "consultar un modelo grande en la nube",
            f"Mandar tu pregunta (sin datos personales) a {eleccion.modelo} en GitHub Models. Te quedan {restantes} consultas hoy.",
            Riesgo.EXTERNO))
        if not ok:
            return None
        historial = [{"role": m["role"], "content": str(m.get("content", ""))} for m in conv.mensajes[-6:] if m.get("role") in ("user", "assistant")]
        try:
            r = self.nube.conversar(eleccion.modelo, [{"role": "system", "content": "Responde en español de México, claro y directo."},
                                                      *historial, {"role": "user", "content": texto}])
        except ErrorNube as e:
            ev("estado", {"texto": str(e)})
            return None
        return f"{r.texto}\n\n(Respondió: {r.modelo})"

    def _modo_ahorro(self, ev) -> bool:
        """Con pocas consultas gratis en la nube, se trabaja con menos vueltas y sin la segunda revisión, para que alcancen."""
        if not self.en_nube:
            return False
        try:
            quedan = getattr(self.motor, "restantes_hoy", lambda: None)()
        except Exception:
            quedan = None
        if quedan is None or quedan >= UMBRAL_AHORRO:
            return False
        ev("estado", {"texto": (f"Quedan {quedan} consultas gratis hoy en la nube: trabajo en modo ahorro (menos vueltas y "
                                "sin segunda revisión)." if quedan else
                                "Ya no quedan consultas gratis hoy en la nube" + (": contesta el modelo de tu PC."
                                if getattr(self.config, "respaldo_local", False) else " (se reinician a las 18:00)."))})
        return True

    @staticmethod
    def _es_entrega(creados: list[str], final: str, area: str) -> bool:
        return bool(creados) or (area in ("documentos", "programacion", "datos", "diseno") and len(final) > 1500)

    @staticmethod
    def _texto_entrega(creados: list[str], final: str) -> str:
        partes = []
        for ruta in dict.fromkeys(creados):
            p = Path(ruta)
            try:
                if p.suffix.lower() == ".docx":
                    from .oficina.verificar import texto_docx
                    contenido = texto_docx(p)
                elif p.suffix.lower() in (".xlsx", ".pptx"):
                    from .oficina.verificar import revisar
                    rev = revisar(p, visual=False)
                    contenido = rev.resumen() + "\n" + rev.texto[:3000]
                else:
                    contenido = p.read_text(encoding="utf-8", errors="replace")
            except Exception as e:
                contenido = f"(no se pudo leer: {e})"
            partes.append(f"### {p.name}\n{corto(contenido, 3000)}")
        partes.append(f"### Respuesta al usuario\n{final}")
        return "\n\n".join(partes)

    def _revisar(self, texto, final, entorno, area, r, eleccion, caja, permitir_herramienta, conv, sistema, pensar, ev, cancelar) -> str:
        tipo = tipo_de_entrega(entorno.creados, area)
        evidencia = "\n".join(f"{u.nombre}: {corto(u.texto, 300)}" for u in r.usadas[-6:])
        evidencia = "\n\n".join(x for x in (hechos_en_disco(entorno.creados), evidencia) if x)
        ev("estado", {"texto": "Reviso la entrega con un segundo par de ojos…"})
        otra = getattr(self.motor, "segunda_opinion", None)     # que revise otra IA distinta de la que trabajó
        motor_rev = otra() if callable(otra) else self.motor
        try:
            rev = revisar_entrega(motor_rev, eleccion.modelo, texto, self._texto_entrega(entorno.creados, final), tipo, evidencia)
        except ErrorMotor as e:      # sin IA libre para revisar: se entrega lo hecho, sin tirarlo
            ev("estado", {"texto": f"No pude pedir la revisión independiente ahora ({corto(str(e), 120)}); entrego lo hecho."})
            return final + "\n\n(No hubo revisión independiente: las IAs del equipo estaban ocupadas en ese momento.)", None
        if getattr(motor_rev, "quien", ""):
            ev("estado", {"texto": f"Revisó otra IA: {motor_rev.quien}."})
        rev = sin_contradicciones(rev, entorno.creados)
        if not rev.aprobado and rev.para_corregir():
            ev("estado", {"texto": "El revisor encontró problemas; los corrijo."})
            conv.agregar({"role": "user", "content": rev.para_corregir()})
            try:
                r2 = agente(self.motor, eleccion.modelo, conv.para_modelo(sistema), caja, permitir_herramienta, max_vueltas=5,
                            pensar=pensar, cancelar=cancelar)
            except ErrorMotor as e:  # la corrección no pudo hacerse ahora: se entrega lo hecho y se dice qué faltó corregir
                ev("estado", {"texto": f"No pude corregir lo que vio el revisor ({corto(str(e), 120)}); entrego lo hecho."})
                return final + "\n\n**No pude** corregir lo que señaló el revisor (las IAs estaban ocupadas): " + \
                    "; ".join(p.que for p in rev.graves()[:3]) + ". Pídemelo de nuevo en un minuto.", rev
            conv.mensajes = r2.mensajes[1:]
            # si la corrección terminó sin texto (se le acabaron las vueltas en herramientas), queda el resumen anterior
            final = r2.texto.strip() or final
            ev("reemplazar", {"texto": final})
            rev.corregido = True
            return final + "\n\n(Un revisor independiente encontró problemas y los corregí: " + \
                "; ".join(p.que for p in rev.graves()[:3]) + ")", rev
        ev("revision", {"texto": rev.a_texto(), "aprobado": rev.aprobado})
        return final, rev

    # ------------------------------------------------------------------ comandos
    def _comando(self, texto: str, remoto: bool, preguntar, ev) -> str | None:
        partes = texto.split(maxsplit=1)
        cmd, resto = partes[0].lower(), (partes[1].strip() if len(partes) > 1 else "")
        if cmd in ("/ayuda", "/help"):
            return AYUDA_V6 + "\n" + AYUDA
        if cmd == "/recuerda":
            tipo = "preferencia" if re.search(r"\b(prefiero|quiero que|resp[oó]ndeme|h[aá]blame|no me)\b", resto, re.I) else "dato"
            return self.memoria.recordar(resto, tipo)[1]
        if cmd == "/olvida":
            n = self.memoria.olvidar(resto)
            return f"Listo, olvidé {n} cosa(s)." if n else "No encontré nada parecido en la memoria."
        if cmd == "/memoria":
            return self.memoria.listar()
        if cmd == "/habilidades":
            return self.biblioteca.catalogo(maximo_caracteres=12000)
        if cmd == "/habilidad":
            return self._habilidad(resto, preguntar)
        if cmd == "/indexa":
            return self._indexar(resto)
        if cmd == "/programadas":
            tareas = self.programador.listar()
            return "\n".join(f"- {t.nombre}: {t.cuando} — {t.pedido} (última vez: {t.ultima or 'nunca'})" for t in tareas) or "No hay tareas programadas."
        if cmd == "/quitar_programada":
            self.programador.comandos = Comandos(Politica([str(self.carpeta)], preguntar))
            return "Quitada." if self.programador.quitar(resto) else f"No existe la tarea programada {resto}."
        if cmd == "/llave":
            return self._llave(resto, remoto, preguntar)
        if cmd == "/caja":
            return self._caja(resto, remoto, preguntar)
        if cmd == "/nube":
            return self._comando_nube(resto, remoto, preguntar)
        if cmd == "/mente":
            if resto.startswith("olvida"):
                return self.mente.olvidar(resto[len("olvida"):])
            if resto.startswith("limpia"):
                return self.mente.limpiar()
            return self.mente.resumen(self._ultima_conversacion)
        if cmd == "/recuerdas":
            eps = self.mente.buscar(resto)
            if not eps:
                return f"No tengo recuerdos sobre «{resto}»." if resto else "Dime de qué tema: /recuerdas <tema>"
            return "Lo que recuerdo:\n" + "\n".join(f"- {e.fecha[:10]}: «{e.pedido}» → {e.resultado}" for e in eps)
        if cmd == "/lecciones":
            texto_l = self.mente.texto_lecciones()
            try:                                   # las de las tareas /pro (versión 5) siguen existiendo: se muestran juntas
                from .ciclo.lecciones import Lecciones
                de_pro = Lecciones(self.config.ruta("lecciones.json")).items[:10]
            except Exception:
                de_pro = []
            if de_pro:
                texto_l += "\n\nAprendido en tareas largas (/pro):\n" + "\n".join(f"- ({i['veces']}×) {i['texto']}" for i in de_pro)
            return texto_l
        if cmd == "/pendientes":
            return self.mente.texto_pendientes()
        if cmd == "/pendiente":
            partes_p = resto.split()
            if len(partes_p) == 2 and partes_p[0] == "hecho" and partes_p[1].isdigit():
                return self.mente.marcar_hecho(int(partes_p[1]))
            return "Uso: /pendiente hecho <número>  (los números salen en /pendientes)"
        if cmd == "/proyecto":
            return self._proyecto(resto, ev)
        if cmd == "/cola":
            return self._cola(resto)
        if cmd == "/metricas":
            if resto.startswith("tablero"):
                ruta = self.metricas.tablero(self.config.ruta("informes", "tablero.html"))
                return f"Tablero listo: {ruta} (ábrelo con doble clic).\n\n" + self.metricas.texto()
            return self.metricas.texto()
        if cmd == "/aprobar":
            return self.aprobados.aprobar(self._conversacion(self._ultima_conversacion).mensajes, nota=resto)[1]
        if cmd == "/ajuste":
            return self._ajuste(resto)
        if cmd == "/examen":
            return self._examen(resto, ev)
        return atender(texto, proyecto=self.carpeta, config=self.config, cliente=self.motor, preguntar=preguntar,
                       mostrar=lambda s: ev("estado", {"texto": corto(s.splitlines()[0] if s else "", 160)}), ofrecer_modo_pro=False)

    # ------------------------------------------------------------------ versión 8: la nube de GitHub
    def _comando_nube(self, resto: str, remoto: bool, preguntar) -> str:
        from .nube.github import ErrorGitHub, GitHub
        from .nube.ligero import memoria_del_proceso, modulos_pesados
        accion, _, arg = resto.strip().partition(" ")
        c = self.config
        prov = self.proveedor
        if accion in ("", "estado"):
            lineas = [f"Motor: {prov.titulo + ' (nada cargado en tu RAM)' if self.en_nube else 'Ollama en tu PC'}."
                      + (f" La nube está activada, pero falta tu llave {prov.variable}. Para tenerla: {prov.como_obtener_llave}"
                         if self.nube_sin_token else "")
                      + (f" Aviso: {prov.retirado}" if prov and prov.retirado else ""),
                      f"Mi IA usa {memoria_del_proceso():.0f} MB de RAM ahora."]
            if self.en_nube:
                base = getattr(self.motor, "base", self.motor)
                quedan = getattr(self.motor, "restantes_hoy", lambda: None)()
                if quedan is not None:
                    lineas.append(f"Consultas gratis que quedan hoy (sumando tus proveedores): {quedan}"
                                  + (" (se reinician a las 18:00, hora del centro de México)." if quedan < UMBRAL_AHORRO else "."))
                lineas.append(f"Catálogo: {len(base.catalogo.modelos)} modelos ({base.catalogo.origen}).")
                for papel, modelo in (("general", self.enrutador.general), ("rápido", self.enrutador.rapido)):
                    propias = base.cuota.restantes(modelo)
                    cuenta = getattr(self.motor, "_restantes_propias", lambda: quedan)()
                    lineas.append(f"- {papel}: {modelo} · quedan {propias if cuenta is None else min(propias, cuenta)} consultas hoy")
                extras = getattr(self.motor, "extras", [])
                for e in extras:
                    lineas.append(f"- {e.titulo}: {e.modelo_para('general')} · quedan unas {e.restantes()} hoy")
                orden = getattr(self.motor, "orden", None)
                if callable(orden) and extras:
                    from .nube.motor import NOMBRE_TAREA
                    titulos = {base.proveedor.clave: base.proveedor.titulo, **{e.proveedor.clave: e.titulo for e in extras}}
                    reparto = [f"{NOMBRE_TAREA[t]} → {titulos.get(orden(t)[0], orden(t)[0]).split(' (')[0]}"
                               for t in ("planificar", "investigar", "programar", "redactar", "platicar")]
                    lineas.append("Equipo (quién empieza cada tarea; si no puede, sigue otra): " + " · ".join(reparto)
                                  + ". Lo que hace una IA lo revisa otra distinta.")
                faltan = [n for n in ("Groq", "NVIDIA", "Gemini", "Mistral", "Cohere")
                          if not any(e.titulo.startswith(n) or e.titulo.startswith("Google " + n) for e in extras)]
                if faltan and getattr(base, "proveedor", None) is not None and base.proveedor.clave == "openrouter":
                    lineas.append(f"Puedes sumar más IAs gratis al equipo ({', '.join(faltan)}): "
                                  "herramientas\\guardar_llave.ps1 (la llave se pide sin mostrarse).")
            else:
                ayuda = getattr(self.nube, "proveedor", None)
                variable = ayuda.variable if ayuda else "MI_IA_GITHUB_TOKEN"
                modelo_ayuda = self.enrutador.nube_modelo if hasattr(self.enrutador, "nube_modelo") else c.nube_modelo
                lineas.append(f"Consultas a la nube para lo difícil: modo {c.nube_modo}, " + (
                    f"quedan {self.nube.cuota.restantes(modelo_ayuda)} hoy a {modelo_ayuda}." if self.nube.configurado()
                    else f"no está configurada (falta la llave {variable})."))
            lineas.append(f"Repositorio público: {c.repo_publico or '(sin configurar)'} · datos: {c.repo_datos or '(sin configurar)'}")
            return "\n".join(lineas)
        if accion == "memoria":
            pesados = modulos_pesados()
            return f"Mi IA usa {memoria_del_proceso():.0f} MB. Bibliotecas pesadas cargadas: {', '.join(pesados) or 'ninguna'}."
        if accion == "modelos":
            base = getattr(self.motor, "base", None)
            if base is None:
                return "Estás en modo Ollama. Para usar la nube: pon \"motor\": \"openrouter\" en config.json."
            filas = []
            for papel in ("general", "rapido", "codigo", "vision", "razonar"):
                cadena = base.catalogo.cadena(papel)
                filas.append(f"- {papel}: {', '.join(cadena[:5]) or '(ninguno)'} · ~{base.catalogo.capacidad_diaria(papel)} consultas/día en total")
            return "Cadenas de modelos (si a uno se le acaba el límite del día, sigue el siguiente):\n" + "\n".join(filas)
        if accion == "respaldo":
            c.respaldo_local = arg.strip().lower() in ("si", "sí", "on", "1")
            c.guardar()
            return ("Respaldo local activado: si se acaban las consultas del día, uso Ollama y lo descargo de la RAM al terminar."
                    if c.respaldo_local else "Respaldo local desactivado: si se acaban las consultas, te aviso y espero.") + \
                   " (Se aplica al reiniciar Mi IA.)"
        gh = GitHub(abrir=self.abrir_github) if self.abrir_github else GitHub()
        if not gh.configurado():
            return ("Falta tu acceso a GitHub. Lo más fácil: instala GitHub CLI y escribe en una terminal «gh auth login»; "
                    "Mi IA usa esa sesión. Si prefieres un token, créalo en Settings → Developer settings → Fine-grained "
                    "tokens con Contents y Actions (read and write) sobre tus repositorios mi-ia y mi-ia-datos, y guárdalo "
                    "con: setx MI_IA_GITHUB_TOKEN \"tu_token\" (luego abre una terminal nueva). Nunca lo pegues en el chat.")
        try:
            if accion == "conectar":
                if remoto:
                    return "Conectar los repositorios solo se hace desde la PC."
                usuario = gh.usuario()
                c.repo_publico = c.repo_publico or f"{usuario}/mi-ia"
                c.repo_datos = c.repo_datos or f"{usuario}/mi-ia-datos"
                if not preguntar(Solicitud("crear repositorios", f"{c.repo_publico} (PÚBLICO: código y habilidades) y "
                                           f"{c.repo_datos} (PRIVADO: datos cifrados)", Riesgo.RED, "github.com")):
                    return "No creé nada."
                gh.asegurar_repo(c.repo_publico, privado=False, descripcion="Mi IA: asistente personal")
                gh.asegurar_repo(c.repo_datos, privado=True, descripcion="Datos cifrados de Mi IA")
                if c.motor in ("ollama", "github", ""):   # GitHub Models se retiró: la nube que piensa es OpenRouter
                    c.motor = "openrouter"
                c.guardar()
                return (f"Listo: {c.repo_publico} (público) y {c.repo_datos} (privado). Activé el motor de la nube "
                        "(se aplica al reiniciar Mi IA). Siguiente: /nube publicar y /nube guardar.")
            if accion == "publicar":
                if not c.repo_publico:
                    return "Primero: /nube conectar"
                from .nube.repositorio import RepoPublico
                if not preguntar(Solicitud("publicar en GitHub", f"Subir el código y las habilidades de Mi IA a {c.repo_publico} "
                                           "(PÚBLICO: cualquiera lo puede ver; la guardia bloquea datos personales)", Riesgo.RED, "github.com")):
                    return "No publiqué nada."
                privados = [n for n in [c.nombre_usuario] if n] + list(c.nombres_privados)
                rev = RepoPublico(gh, c.repo_publico, privados).publicar(Path(__file__).resolve().parents[1])
                return f"Publicado en https://github.com/{c.repo_publico}\n" + rev.texto()
            if accion in ("guardar", "restaurar"):
                if not c.repo_datos:
                    return "Primero: /nube conectar"
                from .llave.cifrado import cargar_o_crear
                from .nube.boveda import Boveda
                clave, nueva = cargar_o_crear(c.ruta("llave", "llave.bin"))
                b = Boveda(gh, c.repo_datos, c.ruta_datos, c.ruta("nube", "caja", ".keep").parent, clave)
                if accion == "guardar":
                    return b.guardar() + ("\nCreé tu llave de cifrado: respáldala con /llave respaldo <frase>." if nueva else "")
                if remoto:
                    return "Restaurar solo se hace desde la PC."
                if not preguntar(Solicitud("restaurar desde GitHub", "Reemplazar tus datos con los de la caja cifrada del "
                                           "repositorio privado (los cambios locales más nuevos se conservan aparte)",
                                           Riesgo.IRREVERSIBLE, c.repo_datos)):
                    return "No restauré nada."
                return b.restaurar()
            if accion == "habilidades":
                if not c.repo_publico:
                    return "Primero: /nube conectar"
                from .nube.repositorio import RepoPublico
                bajadas = RepoPublico(gh, c.repo_publico).actualizar_habilidades(c.ruta("habilidades", ".keep").parent)
                self.biblioteca = Biblioteca([c.ruta("habilidades")] + CARPETAS_INCLUIDAS)
                return f"Actualicé {len(bajadas)} archivos de habilidades desde {c.repo_publico}."
            if accion == "pruebas":
                gh.lanzar_flujo(c.repo_publico, "pruebas.yml")
                return f"Lancé las pruebas en GitHub Actions: https://github.com/{c.repo_publico}/actions"
        except ErrorGitHub as e:
            return f"GitHub: {e}"
        return ("Comandos: /nube estado · memoria · modelos · conectar · publicar · guardar · restaurar · habilidades · "
                "pruebas · respaldo si|no")

    # ------------------------------------------------------------------ versión 7: proyecto, cola, aprendizaje
    _ultima_conversacion = "principal"

    def _proyecto(self, resto: str, ev=None) -> str:
        mp = MemoriaProyecto(self.carpeta)
        accion, _, arg = resto.partition(" ")
        if accion in ("largo", "continuar", "lista", "plan"):
            return self._comando_proyecto_largo(accion, arg.strip(), ev or (lambda t, d: None))
        if not resto:
            return mp.ruta.read_text(encoding="utf-8") if mp.existe() else \
                "Esta carpeta no tiene memoria de proyecto. Créala con: /proyecto crear <de qué trata el proyecto>"
        if accion == "crear":
            return mp.crear(arg or self.carpeta.name)
        if not mp.existe():
            return "Primero crea la memoria del proyecto: /proyecto crear <de qué trata el proyecto>"
        return mp.agregar(accion.strip().capitalize(), arg)

    # ------------------------------------------------------------------ proyectos largos (por fases)
    def _ejecutor_proyectos(self, ev, carpeta: Path):
        from .metodo.proyecto_largo import EjecutorProyecto
        return EjecutorProyecto(self.config.ruta("proyectos"), lambda instr, conv: self._correr_paso(instr, conv, carpeta, ev),
                                restantes=(lambda: getattr(self.motor, "restantes_hoy", lambda: None)()) if self.en_nube else (lambda: None),
                                al_evento=ev, cancelar=getattr(self, "_cancelar_actual", None))

    def _correr_paso(self, instrucciones: str, conversacion: str, carpeta: Path, ev) -> str:
        """Un paso del proyecto con el agente normal, trabajando dentro de la carpeta del proyecto. El usuario ya aprobó
        escribir y correr programas ahí; lo irreversible y lo que sale de la PC se sigue preguntando."""
        original = getattr(self, "_permitir_actual", None) or (lambda s: False)

        def permitir(sol: dict) -> bool:
            if sol.get("riesgo") in ("LECTURA", "ESCRITURA", "RED"):
                return True
            if sol.get("riesgo") == "EJECUCION" and str(sol.get("objetivo") or carpeta).lower().startswith(str(carpeta).lower()):
                return True
            return original(sol)
        anterior_carpeta, anterior_paso = self.carpeta, getattr(self, "_paso_proyecto", False)
        self.carpeta, self._paso_proyecto = carpeta, True
        try:
            return self.responder(instrucciones, conversacion=conversacion, al_evento=ev, permitir=permitir,
                                  cancelar=getattr(self, "_cancelar_actual", None))
        finally:
            self.carpeta, self._paso_proyecto = anterior_carpeta, anterior_paso

    def _carpeta_para(self, pedido: str) -> Path:
        from .metodo.proyecto_largo import nombre_carpeta
        pedida = ruta_pedida(pedido)
        if pedida is not None:            # si el usuario dijo dónde, ahí va (no a una carpeta inventada)
            return pedida.resolve()
        base = Path(self.config.carpetas_permitidas[0]) if self.config.carpetas_permitidas else self.carpeta
        carpeta = base / nombre_carpeta(pedido)
        n = 2
        while carpeta.exists() and any(carpeta.iterdir()):
            carpeta = base / f"{nombre_carpeta(pedido)}_{n}"
            n += 1
        return carpeta.resolve()

    def _proyecto_largo(self, pedido: str, ev, carpeta: Path | None = None) -> str:
        from .metodo.proyecto_largo import disenar
        carpeta = (carpeta or self._carpeta_para(pedido)).resolve()
        ejecutor = self._ejecutor_proyectos(ev, carpeta)
        quedan = ejecutor._quedan()
        if quedan is not None and quedan < 8:
            return (f"Quedan {quedan} consultas gratis hoy en la nube y un proyecto largo necesita varias. Empiézalo después "
                    "de que se reinicien (18:00, hora del centro de México) con: /proyecto largo <pedido>")
        ev("estado", {"texto": f"Diseño el proyecto (estructura, decisiones y pasos) en {carpeta}…"})
        area = detectar_area(pedido)
        try:
            with self._tarea("planificar"):
                proyecto = disenar(self.motor, self.enrutador.general, pedido, carpeta, herramientas_para(pedido, area, [], False))
        except Exception as e:
            return f"No pude diseñar el proyecto: {e}"
        proyecto.guardar(self.config.ruta("proyectos"))
        ev("texto", {"t": f"**{proyecto.nombre}** — {proyecto.objetivo}\n\nPlan ({len(proyecto.pasos)} pasos, en "
                          f"{carpeta}):\n{proyecto.lista()}\n\n"})
        return ejecutor.construir(proyecto)

    def _comando_proyecto_largo(self, accion: str, arg: str, ev) -> str:
        from .metodo.proyecto_largo import EjecutorProyecto
        consulta = EjecutorProyecto(self.config.ruta("proyectos"), lambda i, c: "")
        if accion == "lista":
            todos = consulta.lista()
            return "\n".join(f"[{p.id}] {p.estado} · {p.hechos()}/{len(p.pasos)} pasos · {p.nombre} · {p.carpeta}" for p in todos[:15]) \
                or "No hay proyectos largos todavía. Empieza uno con: /proyecto largo <qué quieres construir>"
        if accion == "plan":
            p = consulta.buscar(arg)
            return f"{p.nombre} ({p.estado}) — {p.objetivo}\n{p.lista()}" + (f"\nNota: {p.nota}" if p.nota else "") if p else \
                "No encontré ese proyecto. Mira la lista con /proyecto lista"
        if accion == "continuar":
            p = consulta.buscar(arg)
            if p is None:
                return "No hay un proyecto en pausa. Mira la lista con /proyecto lista"
            if p.estado in ("terminado",):
                return f"«{p.nombre}» ya está terminado. El informe está en {p.carpeta}\\INFORME_PROYECTO.md"
            for paso in p.pasos:              # lo que falló se reintenta al continuar
                if paso.estado in ("fallo", "omitido"):
                    paso.estado, paso.intentos, paso.errores = "pendiente", 0, ""
            return self._ejecutor_proyectos(ev, Path(p.carpeta)).construir(p)
        if not arg:
            return "Dime qué construir. Ejemplo: /proyecto largo sistema de inventario para una papelería con reportes en Excel"
        m = re.match(r'en\s+("[^"]+"|\S+)\s+(.*)', arg, re.S)
        carpeta = Path(m.group(1).strip('"')) if m else None
        return self._proyecto_largo(m.group(2) if m else arg, ev, carpeta)

    def _trabajar_en_cola(self, trabajo) -> str:
        return self.responder(trabajo.pedido, conversacion=f"cola-{trabajo.id}", permitir=lambda s: s.get("riesgo") in ("LECTURA", "ESCRITURA"))

    def _cola(self, resto: str) -> str:
        if self.cola is None:
            self.cola = ColaTrabajos(self.config.ruta("cola.json"), self.config.ruta("informes"), self._trabajar_en_cola)
        accion, _, arg = resto.partition(" ")
        if accion == "agregar" and arg:
            t = self.cola.agregar(arg.strip())
            self.cola.arrancar()
            return (f"Agregado a la cola como {t.id}. Trabajo en segundo plano y te aviso al terminar; el informe queda en "
                    f"{self.config.ruta('informes')}. Mientras, solo se permiten acciones de lectura y escritura en tus carpetas "
                    "(nada que salga de la PC ni se borre).")
        if accion == "cancelar" and arg:
            return self.cola.cancelar(arg.strip())
        return self.cola.listar()

    def _ajuste(self, resto: str) -> str:
        n = self.aprobados.contar()
        if resto.startswith("exportar"):
            from .aprender.ajuste_fino import exportar
            registros = self.aprobados.leer()
            sinteticos = Path(__file__).resolve().parents[1] / "datos" / "ajuste_fino" / "sintetico.jsonl"
            if "sinteticos" in resto and sinteticos.exists():
                import json as _json
                registros += [_json.loads(l) for l in sinteticos.read_text(encoding="utf-8").splitlines() if l.strip()]
            if not registros:
                return "Todavía no hay ejemplos. Usa /aprobar cuando una respuesta quede como debía (o /ajuste exportar sinteticos)."
            inf = exportar(registros, self.config.ruta("aprendizaje", "exportado"))
            return inf.texto() + "\nSube train.jsonl y val.jsonl al cuaderno colab/ajuste_fino_qwen.ipynb."
        return (f"Tienes {n} ejemplos aprobados por ti. Con /ajuste exportar los preparo para Colab; con /ajuste exportar sinteticos "
                "les sumo los ~5,000 ejemplos sintéticos incluidos. Recomendación: junta al menos 100 aprobados antes de entrenar.")

    def _examen(self, resto: str, ev) -> str:
        from .aprender import examen as X
        carpeta_informes = self.config.ruta("informes", "examenes")
        anteriores = sorted(Path(carpeta_informes).glob("examen-*.json")) if Path(carpeta_informes).exists() else []

        def asistente_de(carpeta):
            otro = Asistente(self.config, motor=self.motor, biblioteca=self.biblioteca, memoria=MemoriaPersonal(Path(carpeta) / ".datos" / "personal.json"),
                             nube=self.nube, carpeta=carpeta, leer_ram=self.leer_ram, instalados=self.motor.modelos())
            otro.config = self.config
            return otro
        res = X.correr_examen(X.responder_con_asistente(asistente_de), self.enrutador.general, filtro=resto.strip(),
                              al_avance=lambda s: ev("estado", {"texto": s}))
        ruta = res.guardar(carpeta_informes)
        texto = f"Examen: **{res.total}/100** ({len(res.tareas)} tareas). Informe: {ruta}"
        if anteriores:
            import json as _json
            texto += "\n" + X.comparar(_json.loads(anteriores[-1].read_text(encoding="utf-8")), res)
        return texto

    def _habilidad(self, resto: str, preguntar) -> str:
        from .habilidades.instalar import ErrorHabilidad, desinstalar, instalar
        accion, _, arg = resto.partition(" ")
        destino = self.config.ruta("habilidades", "x").parent
        if accion == "instalar" and arg:
            if not preguntar(Solicitud("instalar una habilidad", arg, Riesgo.ESCRITURA, str(destino))):
                return "No instalé la habilidad."
            try:
                nombre, avisos = instalar(Path(arg.strip('"')), destino, reemplazar=True)
            except ErrorHabilidad as e:
                return str(e)
            self.biblioteca.cargar()
            return f"Instalé la habilidad {nombre}." + (" Avisos: " + "; ".join(avisos) if avisos else "")
        if accion == "quitar" and arg:
            ok = desinstalar(arg.strip(), destino)
            self.biblioteca.cargar()
            return f"Quité la habilidad {arg}." if ok else f"No encontré {arg} entre las habilidades que instalaste."
        return "Uso: /habilidad instalar <carpeta|archivo.skill>  o  /habilidad quitar <nombre>"

    def _indexar(self, resto: str) -> str:
        from .memoria.vectores import AlmacenVectores
        carpeta = Path(resto.strip('"')) if resto else self.carpeta
        if not carpeta.is_dir():
            return f"No existe la carpeta {carpeta}."
        if self.apuntes is None:
            self.apuntes = AlmacenVectores(self.config.ruta("memoria.sqlite"), self._embeber)
        c = self.apuntes.indexar_carpeta(carpeta)
        modo = "por significado y por palabras" if self._embeber else "por palabras (instala qwen3-embedding:0.6b para buscar por significado)"
        return (f"Indexé {carpeta}: {c['nuevos']} nuevos, {c['actualizados']} actualizados, {c['sin_cambio']} sin cambios, "
                f"{c['borrados']} quitados, {c['omitidos']} omitidos. Búsqueda {modo}.")

    def _llave(self, resto: str, remoto: bool, preguntar=lambda s: False) -> str:
        from .llave.servidor import Fichas
        from .llave.tunel import detectar, instrucciones, revisar_ollama_expuesto
        fichas = Fichas(self.config.ruta("llave", "fichas.json"))
        accion, _, arg = resto.partition(" ")
        if accion in ("token", "pin", "respaldo", "importar") and remoto:
            return "Eso solo se puede hacer desde la PC (no desde fuera de casa)."
        if accion == "token":
            tipo = arg.strip() or "remoto"
            if tipo not in ("remoto", "local"):
                return "Uso: /llave token remoto  (o local)"
            return f"Token {tipo} nuevo (cópialo ahora; no se vuelve a mostrar y el anterior deja de servir):\n{fichas.crear_token(tipo)}"
        if accion == "pin":
            try:
                fichas.poner_pin(arg.strip())
            except ValueError as e:
                return str(e)
            return "PIN guardado. Se pedirá para acciones peligrosas cuando entres desde fuera de casa."
        if accion == "respaldo":
            from .llave.cifrado import cargar_o_crear, exportar_respaldo
            clave, _ = cargar_o_crear(self.config.ruta("llave", "llave.bin"))
            try:
                return ("Respaldo de tu llave (guárdalo en una USB o en papel, FUERA de esta PC; sin él y sin la frase, "
                        "la caja no se puede abrir en otra computadora):\n" + exportar_respaldo(clave, arg.strip()))
            except Exception as e:
                return str(e)
        if accion == "importar":
            return self._importar_llave(arg, preguntar)
        seguro, aviso = revisar_ollama_expuesto()
        return "\n".join([f"Ollama: {'responde' if self.motor.disponible() else 'NO responde'}. {aviso}",
                          f"PIN: {'configurado' if fichas.tiene_pin() else 'falta (usa /llave pin)'}.",
                          instrucciones(detectar())])

    def _importar_llave(self, arg: str, preguntar) -> str:
        from .llave.cifrado import ErrorCaja, cargar_clave, guardar_clave, huella, importar_respaldo
        texto, _, frase = arg.strip().partition(" ")
        if not texto or not frase.strip():
            return "Uso: /llave importar MIA-LLAVE-1:… tu frase"
        try:
            clave = importar_respaldo(texto, frase.strip())
        except ErrorCaja as e:
            return str(e)
        destino = self.config.ruta("llave", "llave.bin")
        if destino.exists():
            try:
                actual = cargar_clave(destino)
            except ErrorCaja:
                actual = b""
            if actual == clave:
                return "Esa ya es la llave de esta PC."
            if not preguntar(Solicitud("reemplazar la llave de cifrado", "La llave actual se guarda como llave.bin.anterior; "
                                       "lo cifrado con ella ya no se abrirá con la nueva.", Riesgo.IRREVERSIBLE, str(destino))):
                return "No cambié la llave."
            destino.replace(destino.with_name("llave.bin.anterior"))
        guardar_clave(clave, destino)
        return f"Listo: esta PC ya tiene tu llave (huella {huella(clave)}). Ahora puedes usar /caja restaurar."

    def _caja(self, resto: str, remoto: bool, preguntar) -> str:
        from .llave.caja import Caja
        from .llave.cifrado import ErrorCaja, cargar_o_crear
        if not self.config.carpeta_caja:
            return ("Falta elegir la carpeta de la caja: pon \"carpeta_caja\" en config.json (por ejemplo, una carpeta de "
                    "Google Drive o OneDrive). Los datos se guardan cifrados.")
        clave, nueva = cargar_o_crear(self.config.ruta("llave", "llave.bin"))
        caja = Caja(self.config.ruta_datos, self.config.carpeta_caja, clave)
        accion = resto.strip() or "estado"
        try:
            if accion == "guardar":
                texto = caja.guardar().a_texto()
                return texto + ("\nCreé tu llave de cifrado: haz su respaldo con /llave respaldo <frase>." if nueva else "")
            if accion == "restaurar":
                if remoto:
                    return "Restaurar solo se hace desde la PC."
                if not preguntar(Solicitud("restaurar la caja", "Reemplazar tus datos con los de la caja (los cambios locales más nuevos se conservan aparte)",
                                           Riesgo.IRREVERSIBLE, str(self.config.ruta_datos))):
                    return "No restauré nada."
                return caja.restaurar().a_texto()
            return caja.estado()
        except ErrorCaja as e:
            return str(e)

    # ------------------------------------------------------------------ estado para la página
    def estado(self) -> dict:
        return {"motor": self.proveedor.clave if self.en_nube else "ollama", "modelos": {"general": self.enrutador.general, "rapido": self.enrutador.rapido, "vision": self.enrutador.modelo_vision(),
                            "embeddings": self.modelo_embeddings},
                "contexto": self.motor.num_ctx, "habilidades": len(self.biblioteca.habilidades), "recuerdos": len(self.memoria.hechos),
                "nube": {"configurada": self.nube.configurado(), "restantes": self.nube.cuota.restantes(self.config.nube_modelo)}}


IGNORAR_CARPETAS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
MAX_ARCHIVOS_FOTO = 3000


def foto_de_carpeta(carpeta) -> dict[str, float]:
    """Ruta → fecha de cambio de los archivos de la carpeta de trabajo (hasta 2 niveles y 3000 archivos: barato)."""
    foto: dict[str, float] = {}
    try:
        base = Path(carpeta)
        pendientes = [(base, 0)]
        while pendientes and len(foto) < MAX_ARCHIVOS_FOTO:
            actual, nivel = pendientes.pop()
            for p in actual.iterdir():
                if p.name in IGNORAR_CARPETAS or p.name.startswith("."):
                    continue
                if p.is_dir():
                    if nivel < 2:
                        pendientes.append((p, nivel + 1))
                elif len(foto) < MAX_ARCHIVOS_FOTO:
                    foto[str(p)] = p.stat().st_mtime
    except OSError:
        pass
    return foto


def sumar_nuevos(creados: list[str], carpetas: list[str], antes: dict[str, float]) -> None:
    """Agrega a la entrega lo que apareció o cambió en las carpetas vigiladas (sin repetir)."""
    for carpeta in carpetas:
        for nuevo in archivos_nuevos(carpeta, antes):
            if nuevo not in creados:
                creados.append(nuevo)


def archivos_nuevos(carpeta, antes: dict[str, float]) -> list[str]:
    """Archivos que aparecieron o cambiaron desde la foto, del más viejo al más nuevo."""
    despues = foto_de_carpeta(carpeta)
    nuevos = [(t, r) for r, t in despues.items() if r not in antes or t > antes[r]]
    return [r for _, r in sorted(nuevos)]
