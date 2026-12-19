"""El ciclo completo de trabajo profesional, en 5 fases.

    1. Entender antes de tocar nada: pedido, reglas, lecciones, contexto del proyecto y medición de la PC.
    2. Planear: pasos comprobables, ordenados por dependencias, con riesgos a la vista.
    3. Hacer: un paso a la vez, con cambios pequeños; cada paso se comprueba al terminar y, si falla,
       se busca la causa real (máximo N intentos, cambiando de estrategia si el fallo se repite).
    4. Verificar todo: sintaxis de lo que cambió, pruebas del proyecto y auditoría del área.
    5. Cerrar: informe honesto, lecciones sin datos personales y estado guardado para reanudar.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Callable

from ..areas import detectar_area, lista, normalizar
from ..contexto.proyecto import IndiceProyecto
from ..herramientas.archivos import Archivos
from ..herramientas.comandos import Comandos
from ..nucleo.bitacora import Bitacora, corto
from ..nucleo.config import Config
from ..nucleo.estado import EstadoTarea
from ..nucleo.llm import ClienteOllama, ErrorLLM, Modelos
from ..nucleo.permisos import Politica, Riesgo, Solicitud, preguntar_consola
from ..nucleo.privacidad import censurar
from ..nucleo.vigilante import ram_libre_gb, se_puede
from .corrector import Corrector
from .ejecutor import Ejecutor
from .informe import Informe
from .lecciones import Lecciones
from .plan import Plan, a_texto, ordenar, plan_por_plantilla, planear
from .verificador import Verificador


# Verbos que piden cambiar algo del proyecto (sin acentos: se compara con el pedido normalizado).
CAMBIOS = r"\b(agrega|anade|crea|cambia|arregla|corrige|quita|elimina|pon|implementa|mueve|renombra|actualiza|conecta)\b"

class ModoPro:
    def __init__(self, config: Config | None = None, cliente=None, preguntar: Callable[[Solicitud], bool] = preguntar_consola,
                 responder: Callable[[str], str] | None = None, mostrar: Callable[[str], None] = print,
                 leer_ram: Callable[[], float | None] = ram_libre_gb, revision_final: bool = True):
        self.config = config or Config.cargar()
        self.cliente = cliente or ClienteOllama(self.config.ollama_url, self.config.segundos_por_llamada)
        self.modelos = Modelos(self.cliente, self.config.modelo_general, self.config.modelo_codigo,
                               self.config.modelo_rapido, self.config.modelo_vision, leer_ram=leer_ram)
        self.preguntar = preguntar
        self.responder = responder
        self.mostrar = mostrar
        self.leer_ram = leer_ram
        self.revision_final = revision_final
        self.lecciones = Lecciones(self.config.ruta("lecciones.json"))

    # ------------------------------------------------------------------ API
    def trabajar(self, pedido: str, proyecto: str | Path = ".", area: str | None = None) -> tuple[Informe, EstadoTarea]:
        estado = EstadoTarea(pedido=censurar(pedido), proyecto=str(Path(proyecto).resolve()), area=area or detectar_area(pedido))
        return self._correr(estado, pedido)

    def reanudar(self, id_tarea: str, pedido_original: str | None = None) -> tuple[Informe, EstadoTarea]:
        estado = EstadoTarea.cargar(self.config.ruta_datos / "tareas", id_tarea)
        return self._correr(estado, pedido_original or estado.pedido)

    # ------------------------------------------------------------------ ciclo
    def _correr(self, estado: EstadoTarea, pedido: str) -> tuple[Informe, EstadoTarea]:
        inicio = time.monotonic() - estado.segundos
        carpeta_tareas = self.config.ruta_datos / "tareas"
        bit = Bitacora(self.config.ruta("tareas", estado.id + ".jsonl"), self.mostrar)
        informe = Informe(pedido=estado.pedido)
        llamadas_inicio = self.cliente.llamadas - estado.llamadas_llm
        raiz = Path(estado.proyecto)

        # ---------------- Fase 1: entender y medir
        bit.nota(f"Fase 1 · Entiendo el pedido ({estado.area}) y reviso el proyecto {raiz.name}.")
        if not raiz.is_dir():
            informe.pendiente.append(f"La carpeta del proyecto no existe: {raiz}")
            return self._cerrar(estado, informe, bit, inicio, llamadas_inicio, carpeta_tareas)
        ram = self.leer_ram()
        if ram is not None and ram < self.config.ram_minima_gb:
            informe.pendiente.append(f"Solo hay {ram:.1f} GB de RAM libre: no empiezo para no congelar la PC. "
                                     "Cierra programas (navegador, OneDrive) y vuelve a pedírmelo.")
            return self._cerrar(estado, informe, bit, inicio, llamadas_inicio, carpeta_tareas)
        if not self._responde():
            informe.pendiente.append(f"No empecé: Ollama no responde en {self.config.ollama_url}. Ábrelo (la app de Ollama "
                                     "o «ollama serve») y vuelve a pedírmelo; no cambié nada.")
            return self._cerrar(estado, informe, bit, inicio, llamadas_inicio, carpeta_tareas)
        indice = IndiceProyecto(raiz).construir()
        if estado.area == "general" and indice.tipo != "otro" and re.search(CAMBIOS, normalizar(pedido)):
            # "agrega la página de precios" no nombra el área, pero en un proyecto de código es programación:
            # así se usa el modelo de código, su lista de revisión y la auditoría de seguridad.
            estado.area = "programacion"
            bit.nota(f"El pedido no dice el área, pero el proyecto es de código ({indice.tipo}): uso la lista de programación.")
        papel = "codigo" if estado.area == "programacion" else "general"
        cabe, motivo = se_puede("modelo_7b", self.leer_ram)
        if not cabe:
            papel = "rapido"
            bit.nota("Poca RAM para un modelo de 7B: uso el modelo rápido. " + motivo)
            informe.no_probado.append("Se usó el modelo rápido por falta de RAM; la calidad puede ser menor.")
        modelo = self.modelos.para(papel)
        politica = Politica([str(raiz)] + list(self.config.carpetas_permitidas), self.preguntar,
                            self.config.permitir_internet_lectura)
        archivos = Archivos(politica, self.config.ruta("respaldos", estado.id, "x").parent)
        comandos = Comandos(politica)
        lecciones = self.lecciones.relevantes(pedido, estado.area)
        contexto = indice.contexto_para(pedido)
        bit.evento("entender", area=estado.area, modelo=modelo, archivos=len(indice.archivos), lecciones=len(lecciones))

        # ---------------- Fase 2: planear
        if estado.plan is None:
            bit.nota("Fase 2 · Planeo pasos pequeños y comprobables.")
            plan_de_plantilla = False
            try:
                plan = planear(self.cliente, modelo, pedido, contexto, lecciones, lista(estado.area),
                               self.config.max_pasos, self.config.contexto_tokens)
            except ErrorLLM as e:
                bit.nota(f"El modelo no dio un plan válido ({e}); uso un plan de plantilla.")
                plan = plan_por_plantilla(estado.area, pedido, indice.comandos_de_prueba())
                plan_de_plantilla = True
            if plan.preguntas:
                respuestas = []
                for pregunta in plan.preguntas[:3]:
                    if self.responder:
                        respuestas.append(f"{pregunta} → {self.responder(pregunta)}")
                    else:
                        plan.supuestos.append(f"No pude preguntar «{pregunta}»; seguí con la opción más prudente.")
                if respuestas:
                    contexto += "\n\nRESPUESTAS DEL USUARIO:\n" + "\n".join(respuestas)
            if any(p.riesgo == "alto" for p in plan.pasos):
                d = politica.decidir(Solicitud("plan con pasos de riesgo alto", a_texto(plan), Riesgo.EXTERNO))
                if not d.permitido:
                    plan.pasos = [p for p in plan.pasos if p.riesgo != "alto"]
                    informe.pendiente.append("Quité los pasos de riesgo alto porque no se autorizaron.")
            estado.plan = plan.a_dict()
            estado.fase = "hacer"
            estado.guardar(carpeta_tareas)
            bit.nota("Plan:\n" + a_texto(plan))
            bit.evento("plan", pasos=len(plan.pasos), plantilla=plan_de_plantilla, objetivo=corto(plan.objetivo, 160))
        else:
            plan = Plan.desde_dict(estado.plan)
            bit.nota(f"Reanudo la tarea {estado.id}: {len(estado.pasos_hechos)} de {len(plan.pasos)} pasos ya hechos.")
        informe.no_probado += [f"Supuesto: {s}" for s in plan.supuestos]

        # ---------------- Fase 3: hacer, paso a paso
        verificador = Verificador(comandos, raiz, self.cliente, self.modelos.para("rapido"))
        ejecutor = Ejecutor(self.cliente, modelo, archivos, comandos, raiz, self.config.max_acciones_por_paso,
                            nota=bit.nota, num_ctx=self.config.contexto_tokens, evento=bit.evento)
        corrector = Corrector(self.config.max_intentos_por_paso)
        fallidos: set[int] = set()
        resumenes: list[str] = []
        modelo_caido = ""
        try:
            for paso in ordenar(plan):
                if paso.id in estado.pasos_hechos:
                    continue
                if set(paso.depende_de) & fallidos:
                    informe.pendiente.append(f"Paso {paso.id} ({paso.descripcion}) no se hizo porque depende de uno que falló.")
                    fallidos.add(paso.id)
                    continue
                agotado = self._presupuesto_agotado(inicio, llamadas_inicio)
                if agotado:
                    informe.pendiente.append(f"Me detuve antes del paso {paso.id}: {agotado}. Puedes reanudar con el id {estado.id}.")
                    break
                ram = self.leer_ram()
                if ram is not None and ram < self.config.ram_minima_gb:
                    informe.pendiente.append(f"Me detuve antes del paso {paso.id}: la RAM libre bajó a {ram:.1f} GB. Reanuda con el id {estado.id}.")
                    break
                bit.nota(f"Fase 3 · Paso {paso.id}/{len(plan.pasos)}: {paso.descripcion}")
                ctx_paso = contexto + ("\n\nPASOS ANTERIORES:\n" + "\n".join(resumenes[-6:]) if resumenes else "")
                res = ejecutor.ejecutar(paso, ctx_paso)
                self._seguir_si_responde(res)
                evidencia_paso = "\n".join(res.observaciones)[-4000:]
                ver = verificador.comprobar(paso.verificacion, evidencia_paso)
                bit.evento("verificacion", paso=paso.id, clase=ver.tipo, ok=ver.ok, fuerte=ver.fuerte, detalle=corto(ver.detalle, 200))
                hubo_fallo = None
                while not ver.ok:
                    decision, diag = corrector.registrar(paso.id, (ver.evidencia or "") + "\n" + ver.detalle)
                    bit.evento("fallo", paso=paso.id, categoria=diag.categoria, decision=decision, mensaje=diag.mensaje)
                    hubo_fallo = hubo_fallo or diag
                    if diag.categoria == "negado":
                        bit.nota(f"  ✗ {corto(ver.detalle, 160)} No insisto.")
                        break
                    if decision == "detener" or self._presupuesto_agotado(inicio, llamadas_inicio):
                        break
                    bit.nota(f"  ✗ La comprobación falló ({diag.categoria}: {corto(diag.mensaje, 110)}). Busco la causa real.")
                    res = ejecutor.ejecutar(paso, ctx_paso, Corrector.instruccion(decision, diag, (ver.evidencia or ver.detalle)))
                    self._seguir_si_responde(res)
                    evidencia_paso = "\n".join(res.observaciones)[-4000:]
                    ver = verificador.comprobar(paso.verificacion, evidencia_paso)
                    bit.evento("verificacion", paso=paso.id, clase=ver.tipo, ok=ver.ok, fuerte=ver.fuerte, detalle=corto(ver.detalle, 200))
                estado.archivos_cambiados = sorted(set(estado.archivos_cambiados) | set(archivos.cambiados))
                if ver.ok:
                    estado.pasos_hechos.append(paso.id)
                    resumenes.append(f"Paso {paso.id}: {res.resumen or paso.descripcion}")
                    if ver.fuerte:
                        informe.agregar_probado(f"Paso {paso.id}: {paso.descripcion}", ver.detalle + (" · " + ver.evidencia.splitlines()[0] if ver.evidencia else ""))
                    else:
                        informe.hecho.append(f"Paso {paso.id}: {paso.descripcion} (revisado por el modelo, sin prueba automática)")
                    if hubo_fallo:
                        informe.errores_corregidos.append(f"Paso {paso.id}: {hubo_fallo.categoria} — {corto(hubo_fallo.mensaje, 150)}")
                        self.lecciones.agregar(f"{estado.area}: un fallo de tipo {hubo_fallo.categoria} ({corto(hubo_fallo.mensaje, 120)}) "
                                               f"se resolvió revisando la causa: {hubo_fallo.pista}", estado.area, estado.id)
                    bit.nota(f"  ✓ Comprobado: {corto(ver.detalle, 120)}")
                else:
                    fallidos.add(paso.id)
                    if hubo_fallo and hubo_fallo.categoria == "negado":
                        informe.pendiente.append(f"Paso {paso.id} ({paso.descripcion}) no se hizo: {corto(ver.detalle, 200)} "
                                                 "Si quieres que lo haga, vuelve a pedirlo y autoriza la acción.")
                    else:
                        informe.pendiente.append(f"Paso {paso.id} ({paso.descripcion}) no pasó su comprobación tras "
                                                 f"{len(corrector.historial.get(paso.id, []))} intentos: {corto(ver.detalle, 200)}")
                    bit.nota(f"  ✗ El paso {paso.id} no se pudo completar; sigo con lo que no depende de él.")
                estado.resultados[str(paso.id)] = {"ok": ver.ok, "detalle": ver.detalle[:500], "acciones": len(res.acciones)}
                estado.llamadas_llm = self.cliente.llamadas - llamadas_inicio
                estado.segundos = time.monotonic() - inicio
                estado.guardar(carpeta_tareas)
        except ErrorLLM as e:
            # Ollama se cerró o se quedó sin memoria a media tarea: no se pierde el avance ni el informe.
            modelo_caido = str(e)
            informe.pendiente.append(f"Me detuve: el modelo dejó de responder ({corto(modelo_caido, 160)}).")
            bit.nota("✗ El modelo dejó de responder; guardo el avance y verifico lo que ya cambió.")
            bit.evento("modelo_caido", mensaje=corto(modelo_caido, 300))
            estado.llamadas_llm = self.cliente.llamadas - llamadas_inicio
            estado.segundos = time.monotonic() - inicio
            estado.guardar(carpeta_tareas)

        # ---------------- Fase 4: verificar todo
        bit.nota("Fase 4 · Verifico todo lo que cambió.")
        estado.fase = "verificar"
        cambiados = [c for c in estado.archivos_cambiados if Path(c).exists()]
        for v in verificador.sintaxis_de(cambiados):
            (informe.agregar_probado(v.detalle, v.evidencia) if v.ok and v.fuerte else
             informe.pendiente.append(v.detalle + ": " + v.evidencia[:200]) if not v.ok else informe.no_probado.append(v.detalle))
        pruebas = IndiceProyecto(raiz).construir().comandos_de_prueba()
        if cambiados and pruebas:
            for v in verificador.correr_pruebas(pruebas):
                if v.ok:
                    informe.agregar_probado("Pruebas del proyecto", v.evidencia.splitlines()[0] if v.evidencia else v.detalle)
                else:
                    informe.pendiente.append("Las pruebas del proyecto fallan: " + v.detalle + " " + v.evidencia[:300])
        elif cambiados:
            informe.no_probado.append("El proyecto no tiene pruebas automáticas: el comportamiento completo no se probó.")
        self._auditar_area(estado.area, cambiados, informe)
        if self.revision_final and cambiados and not modelo_caido and not self._presupuesto_agotado(inicio, llamadas_inicio):
            try:
                criterio = "Se cumplió el pedido y esta lista: " + " | ".join(lista(estado.area))
                v = verificador.revision(criterio, f"PEDIDO: {pedido}\n\nINFORME PARCIAL:\n{informe.texto()[:4000]}")
                (informe.hecho if v.ok else informe.no_probado).append(f"Revisión crítica del modelo: {v.detalle[:300]}")
            except ErrorLLM:
                informe.no_probado.append("No se pudo hacer la revisión crítica final del modelo.")
        if pruebas:
            self.lecciones.agregar(f"En el proyecto {raiz.name} las pruebas se corren con: {', '.join(pruebas)}", estado.area, estado.id)
        return self._cerrar(estado, informe, bit, inicio, llamadas_inicio, carpeta_tareas, plan, fallidos)

    # ------------------------------------------------------------------ utilidades
    def _responde(self) -> bool:
        try:
            return bool(self.cliente.disponible())
        except Exception:
            return False

    def _seguir_si_responde(self, res) -> None:
        """Si el ejecutor falló y el modelo ya no responde, se corta la fase 3 (no es un error del paso)."""
        if getattr(res, "error", "") and not self._responde():
            raise ErrorLLM(res.error)

    def _presupuesto_agotado(self, inicio: float, llamadas_inicio: int) -> str:
        if (time.monotonic() - inicio) / 60 > self.config.max_minutos:
            return f"se acabó el tiempo máximo ({self.config.max_minutos} min)"
        if self.cliente.llamadas - llamadas_inicio >= self.config.max_llamadas_llm:
            return f"se alcanzó el máximo de {self.config.max_llamadas_llm} llamadas al modelo"
        return ""

    def _auditar_area(self, area: str, cambiados: list[str], informe: Informe) -> None:
        from . import auditoria
        for linea_ok, linea_mal in auditoria.auditar(area, cambiados):
            if linea_ok:
                informe.agregar_probado(linea_ok[0], linea_ok[1])
            if linea_mal:
                informe.pendiente.append(linea_mal)

    def _cerrar(self, estado: EstadoTarea, informe: Informe, bit: Bitacora, inicio: float, llamadas_inicio: int,
                carpeta: Path, plan: Plan | None = None, fallidos: set[int] | None = None) -> tuple[Informe, EstadoTarea]:
        bit.nota("Fase 5 · Cierro: informe honesto y lecciones.")
        estado.fase = "cerrado"
        estado.segundos = time.monotonic() - inicio
        estado.llamadas_llm = self.cliente.llamadas - llamadas_inicio
        informe.minutos = round(estado.segundos / 60, 2)
        informe.llamadas_llm = estado.llamadas_llm
        informe.archivos = estado.archivos_cambiados
        if estado.archivos_cambiados:
            informe.hecho.insert(0, f"Cambié {len(estado.archivos_cambiados)} archivo(s); hay respaldo de cada uno en "
                                    f"{self.config.ruta_datos / 'respaldos' / estado.id}.")
            informe.te_toca.append("Revisa los cambios (por ejemplo con 'git diff') antes de publicarlos.")
        total = len(plan.pasos) if plan else 0
        informe.exito = bool(plan) and not fallidos and len(estado.pasos_hechos) == total and not informe.pendiente
        estado.terminado = informe.exito
        if not informe.exito and plan:
            if fallidos or len(estado.pasos_hechos) < total:
                informe.te_toca.append(f"Si quieres que siga, pídeme reanudar la tarea {estado.id}.")
            else:
                # Todos los pasos se hicieron: lo pendiente viene de la verificación final; reanudar no lo arreglaría.
                informe.te_toca.append("Los pasos se hicieron, pero la verificación final encontró pendientes: "
                                       "pídeme una tarea nueva para corregirlos (por ejemplo, «corrige los pendientes de accesibilidad»).")
        ram = self.leer_ram()
        if ram is not None:
            informe.hecho.append(f"RAM libre al terminar: {ram:.1f} GB (no dejé procesos abiertos).")
        estado.informe = informe.a_dict()
        estado.guardar(carpeta)
        bit.evento("cierre", exito=informe.exito, minutos=informe.minutos, llamadas=informe.llamadas_llm)
        return informe, estado
