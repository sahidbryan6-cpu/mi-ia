"""Tareas programadas: que Mi IA trabaje sola a cierta hora, aunque el usuario no esté.

Cómo funciona en Windows: se registra una tarea en el Programador de tareas (carpeta \\MiIA\\) con PowerShell
(`Register-ScheduledTask`, que acepta fechas ISO y no depende del idioma de Windows). A la hora indicada,
Windows ejecuta `python -m modo_pro.programador --correr <nombre>`, que hace el pedido con el modo profesional y deja
un informe en .mi_ia\\informes\\.

Seguridad: nadie está frente a la PC para autorizar, así que una tarea programada SOLO puede leer, escribir dentro
de su carpeta y ejecutar programas. Borrar, enviar, publicar, instalar o usar la red para escribir se niega solo;
el informe dice qué quedó pendiente de autorizar.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import platform
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

DIAS = {"lunes": "Monday", "martes": "Tuesday", "miercoles": "Wednesday", "miércoles": "Wednesday", "jueves": "Thursday",
        "viernes": "Friday", "sabado": "Saturday", "sábado": "Saturday", "domingo": "Sunday"}
NUM_DIA = {"Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3, "Friday": 4, "Saturday": 5, "Sunday": 6}
CARPETA_WINDOWS = "\\MiIA\\"


class ErrorProgramacion(ValueError):
    pass


@dataclass
class Programacion:
    tipo: str                 # diario | semanal | horas | una_vez | inicio
    hora: str = ""            # HH:MM
    dia: str = ""             # Monday… (semanal)
    cada: int = 0             # horas
    fecha: str = ""           # YYYY-MM-DD (una_vez)

    def a_texto(self) -> str:
        nombres = {v: k for k, v in DIAS.items() if "é" not in k and "á" not in k}
        return {"diario": f"todos los días a las {self.hora}", "semanal": f"cada {nombres.get(self.dia, self.dia)} a las {self.hora}",
                "horas": f"cada {self.cada} horas", "una_vez": f"una vez, el {self.fecha} a las {self.hora}",
                "inicio": "cada vez que inicias sesión en Windows"}[self.tipo]


def _hora(texto: str) -> str:
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.?\s?m\.?|p\.?\s?m\.?|de la mañana|de la tarde|de la noche)?\b", texto, re.I)
    if not m:
        raise ErrorProgramacion("No entendí la hora. Ejemplo: 08:00 o 6:30 pm.")
    h, mi, sufijo = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").lower().replace(" ", "").replace(".", "")
    if sufijo in ("pm", "delatarde", "delanoche") and h < 12:
        h += 12
    if sufijo in ("am", "delamañana") and h == 12:
        h = 0
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        raise ErrorProgramacion(f"La hora {h}:{mi:02d} no existe.")
    return f"{h:02d}:{mi:02d}"


def interpretar_cuando(texto: str) -> Programacion:
    t = " ".join(texto.lower().split())
    if re.search(r"\bal (iniciar|entrar|prender)", t):
        return Programacion("inicio")
    m = re.search(r"\bcada (\d{1,2}) horas?\b", t)
    if m:
        n = int(m.group(1))
        if not 1 <= n <= 23:
            raise ErrorProgramacion("Cada cuántas horas: entre 1 y 23.")
        return Programacion("horas", cada=n)
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", t)
    if m or t.startswith("una vez"):
        if not m:
            raise ErrorProgramacion("Para una sola vez necesito la fecha como 2026-12-20.")
        try:
            dt.date.fromisoformat(m.group(1))
        except ValueError as e:
            raise ErrorProgramacion(f"La fecha {m.group(1)} no existe.") from e
        return Programacion("una_vez", hora=_hora(t[m.end():] or t), fecha=m.group(1))
    for nombre, ingles in DIAS.items():
        if re.search(rf"\b(cada|semanal|los)\s+{nombre}", t) or re.match(rf"semanal\s+{nombre}", t):
            return Programacion("semanal", hora=_hora(t.split(nombre, 1)[1]), dia=ingles)
    if re.search(r"\b(diario|todos los d[ií]as|cada d[ií]a|diariamente)\b", t):
        return Programacion("diario", hora=_hora(t))
    raise ErrorProgramacion("No entendí cuándo. Ejemplos: 'diario 08:00', 'semanal lunes 18:30', 'cada 3 horas', "
                            "'una vez 2026-12-20 09:00', 'al iniciar sesión'.")


def proxima(p: Programacion, ahora: dt.datetime) -> dt.datetime | None:
    if p.tipo == "inicio":
        return None
    if p.tipo == "horas":
        return ahora + dt.timedelta(hours=p.cada)
    h, m = (int(x) for x in p.hora.split(":"))
    if p.tipo == "una_vez":
        return dt.datetime.fromisoformat(f"{p.fecha}T{p.hora}")
    candidato = ahora.replace(hour=h, minute=m, second=0, microsecond=0)
    if p.tipo == "diario":
        return candidato if candidato > ahora else candidato + dt.timedelta(days=1)
    dias = (NUM_DIA[p.dia] - ahora.weekday()) % 7
    candidato += dt.timedelta(days=dias)
    return candidato if candidato > ahora else candidato + dt.timedelta(days=7)


def _ps(texto: str) -> str:
    return "'" + texto.replace("'", "''") + "'"


def script_powershell(nombre: str, p: Programacion, python: str, carpeta_trabajo: str) -> str:
    disparador = {
        "diario": f"New-ScheduledTaskTrigger -Daily -At {_ps(p.hora)}",
        "semanal": f"New-ScheduledTaskTrigger -Weekly -DaysOfWeek {p.dia} -At {_ps(p.hora)}",
        "horas": f"New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours {p.cada})",
        "una_vez": f"New-ScheduledTaskTrigger -Once -At ([datetime]{_ps(p.fecha + 'T' + p.hora)})",
        "inicio": "New-ScheduledTaskTrigger -AtLogOn",
    }[p.tipo]
    return "; ".join([
        f"$accion = New-ScheduledTaskAction -Execute {_ps(python)} -Argument {_ps('-m modo_pro.programador --correr ' + nombre)} "
        f"-WorkingDirectory {_ps(carpeta_trabajo)}",
        f"$disparador = {disparador}",
        "$ajustes = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries "
        "-ExecutionTimeLimit (New-TimeSpan -Hours 2)",
        f"Register-ScheduledTask -TaskName {_ps(nombre)} -TaskPath {_ps(CARPETA_WINDOWS)} -Action $accion -Trigger $disparador "
        f"-Settings $ajustes -Description {_ps('Tarea de Mi IA')} -Force | Out-Null",
        "Write-Output 'registrada'"])


def linea_cron(nombre: str, p: Programacion, python: str, carpeta_trabajo: str) -> str:
    cmd = f"cd {carpeta_trabajo} && {python} -m modo_pro.programador --correr {nombre}"
    if p.tipo == "inicio":
        return f"@reboot {cmd}"
    if p.tipo == "horas":
        return f"0 */{p.cada} * * * {cmd}"
    h, m = (int(x) for x in p.hora.split(":"))
    if p.tipo == "diario":
        return f"{m} {h} * * * {cmd}"
    if p.tipo == "semanal":
        return f"{m} {h} * * {(NUM_DIA[p.dia] + 1) % 7} {cmd}"
    a, mes, d = p.fecha.split("-")
    return f"{m} {h} {int(d)} {int(mes)} * {cmd}  # una vez ({a})"


@dataclass
class TareaProgramada:
    nombre: str
    cuando: str
    pedido: str
    carpeta: str
    programacion: dict = field(default_factory=dict)
    creada: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="minutes"))
    ultima: str = ""
    resultado: str = ""


class Programador:
    def __init__(self, config, comandos=None, sistema: str | None = None, python: str | None = None):
        self.config = config
        self.comandos = comandos
        self.sistema = sistema or platform.system()
        self.python = python or sys.executable
        self.archivo = config.ruta("programadas.json")

    def _leer(self) -> dict[str, TareaProgramada]:
        try:
            datos = json.loads(Path(self.archivo).read_text(encoding="utf-8"))
            return {n: TareaProgramada(**t) for n, t in datos.items()}
        except (OSError, json.JSONDecodeError, TypeError):
            return {}

    def _guardar(self, tareas: dict[str, TareaProgramada]) -> None:
        Path(self.archivo).write_text(json.dumps({n: asdict(t) for n, t in tareas.items()}, ensure_ascii=False, indent=1), encoding="utf-8")

    def listar(self) -> list[TareaProgramada]:
        return list(self._leer().values())

    def crear(self, nombre: str, cuando: str, pedido: str, carpeta: str, registrar: bool = True) -> tuple[TareaProgramada, str]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,40}", nombre):
            raise ErrorProgramacion("El nombre debe ir en minúsculas, con guiones y sin espacios (por ejemplo: resumen-tareas).")
        if len(pedido.strip()) < 5:
            raise ErrorProgramacion("Falta qué quieres que haga la tarea.")
        prog = interpretar_cuando(cuando)
        tarea = TareaProgramada(nombre, prog.a_texto(), pedido.strip(), str(carpeta), asdict(prog))
        mensaje = f"Programé «{nombre}»: {prog.a_texto()}."
        siguiente = proxima(prog, dt.datetime.now())
        if siguiente:
            mensaje += f" La próxima vez será el {siguiente:%d/%m/%Y a las %H:%M}."
        if registrar:
            ok, detalle = self._registrar(nombre, prog, str(carpeta))
            if not ok:
                raise ErrorProgramacion(f"No pude registrarla en el sistema: {detalle}")
            mensaje += " " + detalle
        tareas = self._leer()
        tareas[nombre] = tarea
        self._guardar(tareas)
        return tarea, mensaje

    def _registrar(self, nombre: str, prog: Programacion, carpeta: str) -> tuple[bool, str]:
        trabajo = str(Path(__file__).resolve().parent.parent)
        if self.sistema == "Windows":
            if not self.comandos:
                return False, "no tengo cómo ejecutar PowerShell"
            r = self.comandos.ejecutar(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                        script_powershell(nombre, prog, self.python, trabajo)], cwd=carpeta, segundos=60)
            return (r.ok and "registrada" in r.salida), ("Quedó en el Programador de tareas (carpeta MiIA)." if r.ok else (r.error or r.motivo or r.salida))
        return True, f"En este sistema agrégala a cron con: {linea_cron(nombre, prog, self.python, trabajo)}"

    def quitar(self, nombre: str) -> bool:
        tareas = self._leer()
        if nombre not in tareas:
            return False
        if self.sistema == "Windows" and self.comandos:
            self.comandos.ejecutar(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                                    f"Unregister-ScheduledTask -TaskName {_ps(nombre)} -TaskPath {_ps(CARPETA_WINDOWS)} -Confirm:$false"],
                                   cwd=tareas[nombre].carpeta, segundos=60)
        del tareas[nombre]
        self._guardar(tareas)
        return True

    def correr(self, nombre: str, cliente=None, leer_ram=None, asistente=None) -> str:
        """Lo que ejecuta Windows a la hora indicada.

        asistente: fábrica `carpeta -> Asistente` (versión 7). Si se da, el pedido lo hace el asistente con sus herramientas,
        que resuelve en una vuelta lo que el ciclo de la versión 5 tardaba minutos en planear (en la PC del usuario: 9 min y
        30 llamadas para crear un archivo de una línea, sin terminarlo). Las reglas son las mismas: solo dentro de la carpeta
        de la tarea, sin ejecutar programas, sin enviar ni publicar y nada irreversible."""
        from .banco import solo_en
        from .ciclo.ciclo import ModoPro
        tareas = self._leer()
        if nombre not in tareas:
            return f"No existe la tarea programada {nombre}."
        t = tareas[nombre]
        extra = {"leer_ram": leer_ram} if leer_ram else {}
        try:
            if t.pedido.strip().lower() == "/caja guardar":      # respaldo cifrado diario: no necesita al modelo
                texto, t.resultado = self._guardar_caja()
            elif asistente is not None:
                texto, t.resultado = self._correr_con_asistente(asistente, t)
            else:
                informe, estado = ModoPro(self.config, cliente, solo_en(t.carpeta), mostrar=lambda _: None, **extra).trabajar(t.pedido, t.carpeta)
                texto = informe.texto()
                t.resultado = "éxito" if informe.exito else "con pendientes"
        except Exception as e:   # una tarea que falla deja constancia, no truena en silencio
            import traceback
            from .nucleo.privacidad import censurar
            rastro = "".join(traceback.format_exception(e)[-6:])   # lo último de la traza, para encontrar la causa
            texto = f"La tarea programada {nombre} falló: {type(e).__name__}: {e}\n\n```\n{censurar(rastro)}```"
            t.resultado = "falló"
        t.ultima = dt.datetime.now().isoformat(timespec="minutes")
        tareas[nombre] = t
        self._guardar(tareas)
        destino = self.config.ruta("informes", f"{nombre}-{dt.datetime.now():%Y%m%d-%H%M}.md")
        destino.write_text(f"# Tarea programada: {nombre}\n\nPedido: {t.pedido}\n\n{texto}\n", encoding="utf-8")
        return texto


    @staticmethod
    def _correr_con_asistente(fabrica, t: TareaProgramada) -> tuple[str, str]:
        from .nucleo.permisos import Riesgo, dentro_de
        permitidos = {Riesgo.LECTURA.name, Riesgo.ESCRITURA.name, Riesgo.RED.name}

        def permitir(solicitud: dict) -> bool:
            objetivo = solicitud.get("objetivo") or ""
            return solicitud.get("riesgo") in permitidos and (not objetivo or dentro_de(objetivo, [t.carpeta]))

        final = fabrica(t.carpeta).responder(t.pedido, conversacion=f"programada-{t.nombre}", permitir=permitir)
        return final, ("con pendientes" if "No pude" in final else "éxito")

    def _guardar_caja(self) -> tuple[str, str]:
        """La tarea programada "/caja guardar". Nunca crea una llave nueva: la primera vez se hace a mano, para que el
        usuario reciba el aviso de respaldar la llave."""
        from .llave.caja import Caja
        from .llave.cifrado import ErrorCaja, cargar_clave
        llave = self.config.ruta("llave", "llave.bin")
        if not self.config.carpeta_caja:
            return "Falta \"carpeta_caja\" en config.json.", "falló"
        if not llave.exists():
            return "Todavía no hay llave de cifrado: haz /caja guardar a mano una vez (y su respaldo con /llave respaldo).", "falló"
        try:
            return Caja(self.config.ruta_datos, self.config.carpeta_caja, cargar_clave(llave)).guardar().a_texto(), "éxito"
        except ErrorCaja as e:
            return str(e), "falló"


def main(argv: list[str] | None = None) -> int:
    from .nucleo.config import Config
    a = argparse.ArgumentParser(prog="python -m modo_pro.programador")
    a.add_argument("--correr", help="nombre de la tarea programada a ejecutar ahora")
    a.add_argument("--listar", action="store_true")
    args = a.parse_args(argv)
    p = Programador(Config.cargar())
    if args.listar:
        for t in p.listar():
            print(f"{t.nombre}: {t.cuando} — {t.pedido} (última: {t.ultima or 'nunca'}, {t.resultado or 'sin correr'})")
        return 0
    if args.correr:
        from .asistente import Asistente
        from .motor.ollama import MotorOllama
        texto = p.correr(args.correr, MotorOllama(p.config.ollama_url),
                         asistente=lambda carpeta: Asistente(p.config, carpeta=carpeta))
        print(texto.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8", "replace"))
        return 0
    a.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
