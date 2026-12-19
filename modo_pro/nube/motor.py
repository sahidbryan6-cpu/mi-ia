"""El motor de la nube: la IA piensa en un proveedor de la nube y tu PC solo manda y recibe texto.

El proveedor lo elige `config.motor` (proveedores.py): "openrouter" (modelos gratis; el recomendado) o "github"
(GitHub Models, retirado el 30 de julio de 2026). Los dos hablan el formato de chat completions de OpenAI.

`MotorNube` (antes `MotorGitHub`, que sigue como alias) cumple el mismo contrato que `MotorOllama` (conversar, chat, capacidades, modelos, embeber,
num_ctx…), así que el asistente, el bucle de herramientas, los especialistas, el revisor y el examen funcionan sin
cambios. La diferencia: no hay ningún modelo cargado en tu RAM.

`MotorRotativo` reparte el trabajo entre varios modelos: los límites gratis van por modelo, así que cuando a uno se le
acaba el tope del día (o GitHub responde 429) sigue con el siguiente de su cadena (catalogo.py) y lo avisa. Si todos se
acaban y el usuario lo permitió (`respaldo_local`), usa Ollama con keep_alive 0 (el modelo se descarga de la RAM al
terminar); si no, lo dice con claridad.

Reglas que se mantienen de la versión 6:
- Contraseñas, claves, tarjetas, CURP y RFC **nunca** salen de la PC: si un mensaje los trae, no se envía.
- El token lo crea el usuario (permiso "models: read") y vive en la variable MI_IA_GITHUB_TOKEN; nunca en el chat.
- Cada respuesta dice qué modelo la escribió.
"""
from __future__ import annotations

import base64
import contextlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable

from ..motor.nube import CuotaDiaria, ErrorCuota, ErrorNube, ErrorPrivacidad, revisar_privacidad
from ..motor.ollama import Capacidades, LlamadaHerramienta, Metricas, Respuesta, _a_dict_argumentos
from . import proveedores as P
from .catalogo import Catalogo
from .contexto import ajustar

URL_BASE = P.GITHUB.base


class ErrorLimiteTokens(ErrorNube):
    """La petición no cupo ni recortada (o GitHub dijo tokens_limit_reached)."""


def a_formato_openai(mensajes: list[dict]) -> list[dict]:
    """Del formato de Ollama (argumentos como objeto, 'images' en base64, 'thinking') al de chat completions."""
    salida: list[dict] = []
    pendientes: list[str] = []
    n = 0
    for m in mensajes:
        rol = m.get("role")
        if rol == "assistant":
            nuevo: dict[str, Any] = {"role": "assistant", "content": m.get("content") or ""}
            llamadas = []
            for tc in m.get("tool_calls") or []:
                f = tc.get("function", tc)
                n += 1
                ident = tc.get("id") or f"llamada_{n}"
                args = f.get("arguments") or {}
                llamada = {"id": ident, "type": "function",
                           "function": {"name": f.get("name"), "arguments": args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)}}
                if tc.get("extra_content"):          # firma de pensamiento de Gemini 3: se devuelve tal cual
                    llamada["extra_content"] = tc["extra_content"]
                llamadas.append(llamada)
            if llamadas:
                nuevo["tool_calls"] = llamadas
                pendientes = [ll["id"] for ll in llamadas]
                if not nuevo["content"]:
                    nuevo["content"] = None
            salida.append(nuevo)
        elif rol == "tool":
            ident = m.get("tool_call_id") or (pendientes.pop(0) if pendientes else f"llamada_{n}")
            salida.append({"role": "tool", "tool_call_id": ident, "content": str(m.get("content", ""))})
        else:
            contenido = m.get("content", "")
            if m.get("images"):
                partes = [{"type": "text", "text": str(contenido)}]
                for b64 in m["images"]:
                    tipo = "png" if str(b64).startswith("iVBOR") else "jpeg"
                    partes.append({"type": "image_url", "image_url": {"url": f"data:image/{tipo};base64,{b64}"}})
                contenido = partes
            salida.append({"role": rol or "user", "content": contenido})
    return salida


def _texto_de(m: dict) -> str:
    c = m.get("content")
    if isinstance(c, list):
        return " ".join(p.get("text", "") for p in c if p.get("type") == "text")
    return str(c or "")


class MotorNube:
    def __init__(self, cuota: CuotaDiaria, catalogo: Catalogo | None = None, token: str | None = None, url_base: str = "",
                 segundos: float = 180.0, temperatura: float = 0.3, abrir: Callable[..., Any] = urllib.request.urlopen,
                 esperar: Callable[[float], None] = time.sleep, proveedor: P.Proveedor = P.GITHUB):
        self.cuota = cuota
        self.proveedor = proveedor
        self._token = token if token is not None else os.environ.get(proveedor.variable, "")
        self.url_base = (url_base or proveedor.base).rstrip("/")
        self.catalogo = catalogo or Catalogo(abrir=abrir, proveedor=proveedor)
        if not self.catalogo.modelos:
            self.catalogo.cargar(self._token)
        self.segundos = segundos
        self.temperatura = temperatura
        self._abrir = abrir
        self._esperar = esperar
        self.llamadas = 0
        self.num_ctx = 7600            # el asistente presupuesta con esto; contexto.ajustar es la red de seguridad
        self.keep_alive = 0
        self.ultima: Respuesta | None = None
        self.avisos: list[str] = []
        self.agotado_cuenta = ""       # fecha (UTC) en que el proveedor dijo que se acabó el tope diario de la cuenta
        self._cuenta: tuple[float, int | None] = (0.0, None)

    # ------------------------------------------------------------------ estado
    def configurado(self) -> bool:
        return bool(self._token)

    def disponible(self) -> bool:
        return self.configurado()

    def modelos(self) -> list[str]:
        return list(self.catalogo.modelos)

    def capacidades(self, modelo: str) -> Capacidades:
        m = self.catalogo.get(modelo)
        return Capacidades(herramientas=m.herramientas, pensar=m.razona, vision=m.vision, embeddings=m.embeddings,
                           contexto_max=m.tope()["entrada"], familia=modelo.split("/")[0], conocidas=modelo in self.catalogo.modelos)

    def cargados(self) -> list[dict]:
        return []                      # nada vive en tu RAM

    def precalentar(self, modelo: str) -> bool:
        return True

    def descargar(self, modelo: str) -> bool:
        return True

    def restantes_cuenta(self, ahora: Callable[[], float] = time.time) -> int | None:
        """Consultas gratis que le quedan hoy a la cuenta (OpenRouter lo informa en /key). None si no se sabe.
        Se pregunta como mucho una vez por minuto; preguntar no gasta consultas."""
        if self.agotado_cuenta == hoy_utc():
            return 0
        if self.proveedor is not P.OPENROUTER or not self.configurado():
            return None
        cuando, valor = self._cuenta
        if ahora() - cuando < 60:
            return valor
        valor = None
        try:
            req = urllib.request.Request(self.url_base + "/key", headers={"Authorization": f"Bearer {self._token}",
                                                                          "User-Agent": AGENTE})
            with self._abrir(req, timeout=10) as r:
                datos = json.loads(r.read().decode("utf-8", "replace")).get("data", {})
            libre = datos.get("free_model_daily_requests") or {}
            if "remaining" in libre:
                valor = max(0, int(libre["remaining"]))
        except Exception:
            valor = None
        self._cuenta = (ahora(), valor)
        return valor

    # ------------------------------------------------------------------ HTTP
    def _pedir(self, ruta: str, cuerpo: dict, modelo: str) -> dict:
        p = self.proveedor
        if not self.configurado():
            raise ErrorNube(f"No hay llave de {p.titulo}. Para usarlo: {p.como_obtener_llave}")
        # User-Agent propio: Groq y otros (detrás de Cloudflare) rechazan con 403/1010 el "Python-urllib" de fábrica
        cabeceras = {"Content-Type": "application/json", "User-Agent": AGENTE, **dict(p.cabeceras),
                     "Authorization": f"Bearer {self._token}"}
        req = urllib.request.Request(self.url_base + ruta, data=json.dumps(cuerpo).encode("utf-8"), method="POST", headers=cabeceras)
        for intento in range(3):
            self.llamadas += 1
            try:
                with self._abrir(req, timeout=self.segundos) as r:
                    texto = r.read().decode("utf-8", "replace")
                try:
                    return json.loads(texto)
                except ValueError as e:     # p. ej. GitHub Models retirado contesta un "OK" de texto
                    raise ErrorNube(f"{p.titulo} no devolvió una respuesta de modelo ({texto[:40]!r}). "
                                    + (p.retirado or "¿El servicio cambió?")) from e
            except urllib.error.HTTPError as e:
                detalle = e.read().decode("utf-8", "replace")[:500]
                if e.code == 429:
                    tipo = tipo_de_limite(detalle)
                    if tipo == "dia":
                        self.cuota.bloquear_hoy(modelo)
                        if p is P.OPENROUTER:                # en OpenRouter el tope diario es de la cuenta: todos los gratis
                            self.agotado_cuenta = hoy_utc()
                            raise ErrorCuota(f"Se acabaron por hoy las consultas gratis de tu cuenta de {p.titulo}.") from e
                        raise ErrorCuota(f"Se acabó por hoy el límite gratis de {modelo}.") from e
                    espera = float(e.headers.get("Retry-After") or 0) if e.headers else 0.0
                    espera = espera if 0 < espera <= 20 else (12.0 if tipo == "minuto" else 3.0)
                    if intento < (2 if tipo == "minuto" else 1):                          # por minuto o modelo ocupado: esperar un poco y reintentar
                        self._esperar(espera)
                        continue
                    # ocupado de verdad: que siga el siguiente modelo de la cadena, sin bloquear este todo el día
                    raise ErrorCuota(f"{modelo} está ocupado ahora mismo (límite {('por minuto' if tipo == 'minuto' else 'del proveedor')}).") from e
                if e.code == 400 and ("DEGRADED" in detalle or "cannot be invoked" in detalle):
                    # NVIDIA: el modelo está en mantenimiento ahora mismo; que siga el siguiente modelo o proveedor
                    raise ErrorCuota(f"{modelo} está ocupado ahora mismo (el proveedor lo tiene en mantenimiento).") from e
                if e.code == 413 or "tokens_limit_reached" in detalle or "too large" in detalle.lower():
                    raise ErrorLimiteTokens(f"La petición no cabe en el límite de {modelo}.") from e
                if e.code in (401, 403):
                    raise ErrorNube(("GitHub rechazó el token: ¿venció o le falta el permiso 'models: read'?" if p is P.GITHUB
                                     else f"{p.titulo} rechazó la llave (¿la borraste o venció?).")) from e
                if e.code == 402:
                    self.cuota.bloquear_hoy(modelo)
                    if p is not P.OPENROUTER and ("subscription" in detalle or "billing" in detalle):
                        for otro in list(self.catalogo.modelos):     # p. ej. Mistral: sin plan de pago no hay API para nadie
                            self.cuota.bloquear_hoy(otro)
                        raise ErrorCuota(f"{p.titulo} pide una suscripción de pago para usar su API: no se usa (Mi IA "
                                         "nunca paga). Puedes borrar esa llave.") from e
                    raise ErrorCuota(f"{p.titulo} pide crédito para {modelo}: ese modelo ya no es gratis hoy.") from e
                if e.code == 404:
                    if p is not P.OPENROUTER and p is not P.GITHUB:   # p. ej. Gemini: "ya no está disponible para usuarios nuevos"
                        self.cuota.bloquear_hoy(modelo)
                        raise ErrorCuota(f"{modelo} no está disponible en {p.titulo} hoy; sigo con otro modelo.") from e
                    raise ErrorNube(f"El modelo {modelo} no está en el catálogo de {p.titulo} (o cambió de nombre).") from e
                if e.code in (502, 503, 504) or "high demand" in detalle or "overloaded" in detalle.lower():
                    if intento < 1:
                        self._esperar(2)
                        continue
                    # saturado: que siga el siguiente modelo de la cadena en vez de esperar más
                    raise ErrorCuota(f"{modelo} está ocupado ahora mismo (el proveedor está saturado).") from e
                if e.code >= 500 and intento < 2:
                    self._esperar(2 * (intento + 1))
                    continue
                raise ErrorNube(f"{p.titulo} respondió {e.code}: {detalle[:200]}") from e
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                if isinstance(e, TimeoutError) or "timed out" in str(e):
                    # tardó demasiado: reintentar el mismo modelo solo repite la espera; mejor seguir con otro
                    raise ErrorCuota(f"{modelo} está ocupado ahora mismo (tardó más de {self.segundos:.0f} s).") from e
                if intento < 2:
                    self._esperar(2 * (intento + 1))
                    continue
                raise ErrorNube(f"No hay conexión con {p.titulo} ({e}). Revisa tu internet.") from e
        raise ErrorNube(f"{p.titulo} no respondió después de 3 intentos.")

    # ------------------------------------------------------------------ conversación
    def conversar(self, modelo: str, mensajes: list[dict], herramientas: list[dict] | None = None,
                  pensar: bool | str | None = None, formato: Any = None, opciones: dict | None = None,
                  al_texto: Callable[[str], None] | None = None, al_pensar: Callable[[str], None] | None = None,
                  cancelar: Callable[[], bool] | None = None) -> Respuesta:
        if self.cuota.restantes(modelo) <= 0:
            raise ErrorCuota(f"Ya usé hoy todas las consultas gratis a {modelo}.")
        for m in mensajes:                 # lo que nunca sale de la PC
            revisar_privacidad(_texto_de(m) if m.get("role") != "tool" else str(m.get("content", "")))
        info = self.catalogo.get(modelo)
        tope = info.tope()
        opciones = opciones or {}
        salida_max = min(int(opciones.get("num_predict") or tope["salida"] or 4000), tope["salida"] or 4000)
        msgs = a_formato_openai(mensajes)
        if not info.vision:                # un modelo sin visión no recibe imágenes
            for m in msgs:
                if isinstance(m.get("content"), list):
                    m["content"] = _texto_de(m) + "\n[Imagen omitida: este modelo no ve imágenes.]"
        hs = herramientas if (herramientas and (info.herramientas or modelo not in self.catalogo.modelos)) else None
        aj = ajustar(msgs, hs, tope["entrada"])
        if aj.acciones:
            self.avisos.append(aj.aviso())
        cuerpo: dict[str, Any] = {"model": modelo, "messages": aj.mensajes, "max_tokens": salida_max,
                                  "temperature": float(opciones.get("temperature", self.temperatura))}
        if aj.herramientas:
            cuerpo["tools"] = aj.herramientas
        if formato is not None:
            cuerpo["response_format"] = ({"type": "json_schema", "json_schema": {"name": "respuesta", "schema": formato}}
                                         if isinstance(formato, dict) else {"type": "json_object"})
        if info.razona and self.proveedor is P.GITHUB:   # los o-series de GitHub no aceptan temperatura distinta de 1
            cuerpo.pop("temperature", None)
        inicio = time.monotonic()
        d = self._pedir(self.proveedor.ruta_chat, cuerpo, modelo)
        self.cuota.registrar(modelo)
        if isinstance(d, dict) and d.get("error") and not d.get("choices"):   # OpenRouter puede avisar errores con 200
            detalle = d["error"] if isinstance(d["error"], dict) else {"message": str(d["error"])}
            codigo = int(detalle.get("code") or 0) if str(detalle.get("code") or "").isdigit() else 0
            if codigo == 402 or (codigo == 429 and tipo_de_limite(str(detalle.get("message", ""))) == "dia"):
                self.cuota.bloquear_hoy(modelo)
                if codigo == 429 and self.proveedor is P.OPENROUTER:
                    self.agotado_cuenta = hoy_utc()
                raise ErrorCuota(f"Se acabó por hoy el límite gratis de {modelo}.")
            if codigo == 429:                     # ocupado un momento: que siga otro modelo, sin bloquear este todo el día
                raise ErrorCuota(f"{modelo} está ocupado ahora mismo.")
            raise ErrorNube(f"{self.proveedor.titulo}: {str(detalle.get('message', ''))[:200]}")
        try:
            eleccion = d["choices"][0]
            msg = eleccion.get("message") or {}
        except (KeyError, IndexError, TypeError) as e:
            raise ErrorNube(f"{self.proveedor.titulo} devolvió una respuesta que no entiendo.") from e
        res = Respuesta(modelo=modelo)
        res.texto = msg.get("content") or ""
        res.pensamiento = msg.get("reasoning_content") or msg.get("reasoning") or ""
        for i, tc in enumerate(msg.get("tool_calls") or []):
            f = tc.get("function") or {}
            if f.get("name"):
                res.llamadas.append(LlamadaHerramienta(f["name"], _a_dict_argumentos(f.get("arguments")), i,
                                                       id=str(tc.get("id") or ""), extra=tc.get("extra_content") or None))
        uso = d.get("usage") or {}
        res.metricas = Metricas(tokens_entrada=int(uso.get("prompt_tokens") or aj.tokens),
                                tokens_salida=int(uso.get("completion_tokens") or 0),
                                segundos_total=time.monotonic() - inicio, segundos_generando=time.monotonic() - inicio,
                                motivo_fin={"tool_calls": "stop", "length": "length"}.get(str(eleccion.get("finish_reason")), "stop"))
        if res.pensamiento and al_pensar:
            al_pensar(res.pensamiento)
        if res.texto and al_texto:
            al_texto(res.texto)
        self.ultima = res
        return res

    def chat(self, modelo: str, mensajes: list[dict], formato: Any = None, temperatura: float = 0.2,
             num_ctx: int = 8192, imagenes: list[bytes] | None = None) -> str:
        mensajes = [dict(m) for m in mensajes]
        if imagenes:
            for m in reversed(mensajes):
                if m.get("role") == "user":
                    m["images"] = [base64.b64encode(b).decode("ascii") for b in imagenes]
                    break
        return self.conversar(modelo, mensajes, formato=formato, opciones={"temperature": temperatura}).texto

    def embeber(self, modelo: str, textos: Iterable[str], lote: int = 32, dimensiones: int | None = None) -> list[list[float]]:
        if not self.proveedor.tiene_embeddings:
            raise ErrorNube(f"{self.proveedor.titulo} no da embeddings gratis: se calculan en tu PC.")
        textos = list(textos)
        for t in textos:
            revisar_privacidad(t)
        vectores: list[list[float]] = []
        for i in range(0, len(textos), lote):
            cuerpo: dict[str, Any] = {"model": modelo, "input": textos[i:i + lote]}
            if dimensiones:
                cuerpo["dimensions"] = dimensiones
            d = self._pedir(self.proveedor.ruta_embeddings, cuerpo, modelo)
            self.cuota.registrar(modelo)
            datos = sorted(d.get("data") or [], key=lambda x: x.get("index", 0))
            if len(datos) != len(textos[i:i + lote]):
                raise ErrorNube(f"Embeddings: llegaron {len(datos)} vectores para {len(textos[i:i + lote])} textos.")
            vectores.extend(x["embedding"] for x in datos)
        return vectores


MotorGitHub = MotorNube     # nombre anterior (versión 8 con GitHub Models)


RONDAS_EQUIPO = 2          # si todo el equipo está ocupado, una segunda vuelta después de esperar
ESPERA_EQUIPO = 25.0       # segundos: lo que tarda en reiniciarse un límite por minuto
AGENTE = "MiIA/2.0 (asistente personal; uso personal)"
MAX_MODELOS_POR_PEDIDO = 3      # cuántos modelos distintos se prueban en un mismo pedido antes de rendirse
ENFRIAMIENTO_OCUPADO = 300.0    # segundos que descansa un modelo que respondió "ocupado"
RAM_MINIMA_RESPALDO = 5.0       # GB libres: el modelo pequeño ocupa unos 2.5 GB y Windows necesita margen para no congelarse


# El equipo: cada tarea la empieza la IA que mejor la hace y, si no puede, sigue la siguiente. Así cada una tiene su
# función y además se reparten las consultas gratis del día entre todas (no se gasta todo en una sola).
EQUIPO = {
    # planificar: NVIDIA da el mismo modelo grande que OpenRouter (nemotron ultra 550B) con mucho más límite al día
    "planificar": ("nvidia", "openrouter", "gemini", "groq", "mistral", "cohere", "huggingface"),   # razonar a fondo
    "investigar": ("gemini", "openrouter", "groq", "nvidia", "mistral", "cohere", "huggingface"),   # leer mucho y resumir
    "programar": ("openrouter", "nvidia", "groq", "gemini", "mistral", "huggingface", "cohere"),    # código y herramientas
    "redactar": ("gemini", "mistral", "openrouter", "groq", "nvidia", "cohere", "huggingface"),     # escribir bien en español
    "platicar": ("groq", "gemini", "openrouter", "mistral", "nvidia", "cohere", "huggingface"),     # contestar rápido
    "general": ("openrouter", "groq", "nvidia", "gemini", "mistral", "cohere", "huggingface"),
}
TAREA_DE_PAPEL = {"rapido": "platicar", "codigo": "programar", "razonar": "planificar"}
NOMBRE_TAREA = {"planificar": "Planear", "investigar": "Investigar", "programar": "Programar", "redactar": "Redactar",
                "platicar": "Platicar", "general": "Trabajar"}


class MotorRotativo:
    """Pasa cada pedido al primer modelo de su cadena que todavía tenga cuota hoy."""

    def __init__(self, base: MotorNube, papeles: dict[str, str] | None = None, respaldo=None, respaldo_modelo: str = "",
                 al_aviso: Callable[[str], None] | None = None, leer_ram: Callable[[], float | None] | None = None,
                 ahora: Callable[[], float] = time.monotonic):
        self.base = base
        self.leer_ram = leer_ram           # solo con el Ollama real: con poca RAM el respaldo congelaría la laptop
        self._ahora = ahora
        self.ocupados: dict[str, float] = {}   # modelo → hasta cuándo no se le vuelve a preguntar
        self.extras: list = []             # Groq, Gemini (extras.py): se usan antes del modelo de la PC
        self._avisado_extra = ""
        self._fallos_extra: dict[str, str] = {}     # por qué falló cada IA del equipo en este pedido
        self.dormir = time.sleep                     # se cambia en las pruebas
        self.ultimo = ""                   # qué proveedor contestó la última vez (para pedir una segunda opinión a otro)
        self.tarea = ""                    # qué hace el equipo ahora (planificar, investigar, programar…): ver EQUIPO
        self._avisados_tarea: set = set()
        self.papeles = papeles or {}       # modelo preferido → papel ("openai/gpt-4.1" → "general")
        self.respaldo = respaldo
        self.respaldo_modelo = respaldo_modelo
        self.al_aviso = al_aviso or (lambda texto: None)
        self.avisos: list[str] = []

    def __getattr__(self, nombre):         # num_ctx, cuota, catalogo, capacidades, modelos, cargados, …
        return getattr(self.base, nombre)

    def cadena(self, modelo: str) -> list[str]:
        papel = self.papeles.get(modelo)
        if not papel:
            m = self.base.catalogo.get(modelo)
            papel = "embeddings" if m.embeddings else ("general" if m.nivel == "high" else "rapido")
        return self.base.catalogo.cadena(papel, primero=modelo) or [modelo]

    def _avisar(self, texto: str) -> None:
        self.avisos.append(texto)
        self.al_aviso(texto)

    def conversar(self, modelo: str, mensajes: list[dict], herramientas: list[dict] | None = None, **kw) -> Respuesta:
        try:
            return self._en_la_nube(modelo, mensajes, herramientas, **kw)
        except ErrorPrivacidad as e:
            # contraseñas, tarjetas, CURP…: nunca salen a internet; si hay respaldo local, lo contesta la PC
            if self.respaldo is None or not self.respaldo_modelo:
                raise ErrorPrivacidad(f"{e} Si quieres que lo conteste el modelo de tu PC, activa el respaldo local "
                                      f"(/nube respaldo si).") from None
            self._avisar(f"{e} Lo contesta el modelo de tu PC (no sale a internet).")
            return self._local(mensajes, herramientas, **kw)

    def _local(self, mensajes: list[dict], herramientas: list[dict] | None = None, **kw) -> Respuesta:
        ram = self.leer_ram() if self.leer_ram else None
        if ram is not None and ram < RAM_MINIMA_RESPALDO:
            raise ErrorNube(f"No usé el modelo de tu PC porque solo hay {ram:.1f} GB de RAM libre (necesita unos "
                            f"{RAM_MINIMA_RESPALDO:.0f} GB) y la laptop se congelaría. Cierra programas pesados (navegador "
                            "con muchas pestañas, juegos) o espera a que se reinicien las consultas gratis de la nube.")
        try:
            return self.respaldo.conversar(self.respaldo_modelo, mensajes, herramientas=herramientas, **kw)
        finally:
            try:
                self.respaldo.descargar(self.respaldo_modelo)      # el modelo sale de la RAM al terminar
            except Exception:
                pass

    def _restantes_propias(self) -> int | None:
        f = getattr(self.base, "restantes_cuenta", None)
        return f() if f else None

    def restantes_hoy(self) -> int | None:
        """Consultas gratis que quedan hoy: las de la cuenta principal más las de los proveedores extra (None si no se sabe)."""
        propias = self._restantes_propias()
        if propias is None or not self.extras:
            return propias
        return propias + sum(max(0, e.restantes()) for e in self.extras)

    @contextlib.contextmanager
    def para(self, tarea: str):
        """Mientras dure el bloque, el equipo trabaja en esa tarea (cambia quién la empieza)."""
        antes, self.tarea = self.tarea, tarea
        try:
            yield self
        finally:
            self.tarea = antes

    def orden(self, tarea: str) -> list[str]:
        """Qué proveedores, en qué orden, para una tarea (solo los que hay; el principal entra aunque no esté en la lista)."""
        hay = [self.base.proveedor.clave] + [e.proveedor.clave for e in self.extras]
        preferido = [c for c in EQUIPO.get(tarea, EQUIPO["general"]) if c in hay]
        if self.base.proveedor.clave not in preferido:
            preferido.insert(0, self.base.proveedor.clave)
        return preferido + [c for c in hay if c not in preferido]

    def _en_la_nube(self, modelo: str, mensajes: list[dict], herramientas: list[dict] | None = None, **kw) -> Respuesta:
        agotados: list[str] = []
        self._fallos_extra = {}
        papel = self.papeles.get(modelo, "general")
        tarea = self.tarea or TAREA_DE_PAPEL.get(papel, "general")
        papel_extra = "rapido" if tarea == "platicar" else ("rapido" if papel == "rapido" else "general")
        for ronda in range(RONDAS_EQUIPO):
            probado_principal = False
            for clave in self.orden(tarea):
                if clave == self.base.proveedor.clave:
                    probado_principal = True
                    res = self._con_principal(modelo, agotados, mensajes, herramientas, **kw)
                else:
                    extra = next((e for e in self.extras if e.proveedor.clave == clave), None)
                    res = self._con_extra(extra, papel_extra, mensajes, herramientas, tarea, probado_principal, **kw) if extra else None
                if res is not None:
                    return res
            # todos fallaron, pero si al equipo le quedan consultas es un límite por minuto o un momento ocupado:
            # esperar un poco y volver a intentar es mejor que tirar el trabajo
            if ronda < RONDAS_EQUIPO - 1 and self._fallos_extra and any(e.restantes() > 0 for e in self.extras):
                self._avisar(f"Todas las IAs del equipo están ocupadas este momento; espero {ESPERA_EQUIPO:.0f} s y reintento.")
                self.dormir(ESPERA_EQUIPO)
                self._fallos_extra = {}
                self.ocupados.clear()                       # ya descansaron: en la segunda vuelta se vuelven a probar
                for e in self.extras:
                    getattr(getattr(e, "motor", None), "ocupados", {}).clear()
                continue
            break
        return self._sin_cuota(agotados, mensajes, herramientas, papel=papel, probar_extras=False, **kw)

    def _con_extra(self, extra, papel: str, mensajes, herramientas, tarea: str, despues_del_principal: bool, **kw):
        if extra.restantes() <= 0:
            return None
        try:
            res = extra.conversar(papel, mensajes, herramientas, **kw)
        except ErrorPrivacidad:
            raise
        except ErrorNube as e:
            self._fallos_extra[extra.titulo] = str(e)
            return None
        if despues_del_principal or self._restantes_propias() == 0:   # no fue elección: el principal no tenía consultas
            if self._avisado_extra != extra.titulo:          # se avisa una vez, no en cada vuelta
                self._avisado_extra = extra.titulo
                self._avisar(f"{self.base.proveedor.titulo} no tiene consultas ahora: sigo con {extra.titulo} ({res.modelo}).")
        elif (tarea, extra.titulo) not in self._avisados_tarea:
            self._avisados_tarea.add((tarea, extra.titulo))
            self._avisar(f"Equipo · {NOMBRE_TAREA.get(tarea, tarea)}: lo hace {extra.titulo} ({res.modelo}).")
        self.ultimo = extra.titulo
        return res

    def _con_principal(self, modelo: str, agotados: list[str], mensajes, herramientas, **kw):
        """El proveedor principal (OpenRouter) con su cadena de modelos; None si no pudo."""
        if self._restantes_propias() == 0:          # la cuenta ya no tiene consultas hoy: no se insiste modelo por modelo
            return None
        intentos = 0
        for candidato in self.cadena(modelo):
            if getattr(self.base, "agotado_cuenta", "") == hoy_utc() or intentos >= MAX_MODELOS_POR_PEDIDO:
                break
            if self.base.cuota.restantes(candidato) <= 0 or self.ocupados.get(candidato, 0) > self._ahora():
                agotados.append(candidato)
                continue
            intentos += 1
            try:
                res = self.base.conversar(candidato, mensajes, herramientas=herramientas, **kw)
            except ErrorCuota as e:
                agotados.append(candidato)
                if "ocupado" in str(e):     # que descanse unos minutos en vez de probarlo en cada vuelta
                    self.ocupados[candidato] = self._ahora() + ENFRIAMIENTO_OCUPADO
                continue
            if agotados:
                self._avisar(f"{', '.join(agotados)} no estaba disponible (límite u ocupado); seguí con {candidato}.")
            self.ultimo = self.base.proveedor.titulo
            return res
        return None

    def segunda_opinion(self) -> "OtraOpinion":
        """Un motor que contesta con un proveedor distinto del que hizo el trabajo (para revisar con otros ojos)."""
        return OtraOpinion(self)

    def _con_extras(self, papel: str, mensajes: list[dict], herramientas: list[dict] | None, **kw) -> Respuesta | None:
        for extra in self.extras:
            if extra.restantes() <= 0:
                continue
            try:
                res = extra.conversar(papel, mensajes, herramientas, **kw)
            except ErrorPrivacidad:
                raise
            except ErrorNube as e:
                self._fallos_extra[extra.titulo] = str(e)
                continue
            if self._avisado_extra != extra.titulo:          # se avisa una vez, no en cada vuelta
                self._avisado_extra = extra.titulo
                self._avisar(f"{self.base.proveedor.titulo} no tiene consultas ahora: sigo con {extra.titulo} ({res.modelo}).")
            self.ultimo = extra.titulo
            return res
        return None

    def _sin_cuota(self, agotados: list[str], mensajes: list[dict], herramientas: list[dict] | None = None,
                   papel: str = "general", probar_extras: bool = True, **kw) -> Respuesta:
        res = self._con_extras(papel, mensajes, herramientas, **kw) if probar_extras else None
        if res is not None:
            return res
        del_dia = getattr(self.base, "agotado_cuenta", "") == hoy_utc() or all(
            self.base.cuota.restantes(m) <= 0 for m in agotados) and bool(agotados)
        if self.respaldo is not None and self.respaldo_modelo:
            self._avisar(("Se acabaron por hoy las consultas gratis de la nube" if del_dia else
                          "Los modelos gratis de la nube están ocupados ahora mismo")
                         + "; usé el modelo de tu PC (se descarga de la RAM al terminar).")
            return self._local(mensajes, herramientas, **kw)
        if agotados and not del_dia:
            raise ErrorCuota(f"Los modelos gratis de {self.base.proveedor.titulo} están ocupados ahora mismo "
                             f"({', '.join(agotados)}). Intenta de nuevo en un minuto o activa el respaldo local (/nube respaldo si).")
        con_consultas = [e.titulo for e in self.extras if e.restantes() > 0]
        if con_consultas:
            # al equipo todavía le quedan consultas hoy: fallaron por estar ocupadas o por un error pasajero, no por el día
            motivos = "; ".join(f"{t}: {m[:90]}" for t, m in self._fallos_extra.items() if t in con_consultas)
            raise ErrorCuota(f"{self.base.proveedor.titulo} ya no tiene consultas hoy y {', '.join(con_consultas)} no "
                             "pudieron contestar en este momento (ocupadas o con una falla pasajera"
                             + (f": {motivos}" if motivos else "") + "). Todavía les quedan consultas de hoy: "
                             "intenta de nuevo en un minuto.")
        con_llave = ", ".join(e.titulo for e in self.extras)
        raise ErrorCuota(f"Se acabaron por hoy las consultas gratis de {self.base.proveedor.titulo}"
                         + (f" y de tus otras IAs gratis ({con_llave})" if con_llave else "") + ". "
                         "Opciones (todas gratis): esperar a que se reinicien (OpenRouter: 18:00 del centro de México), "
                         "agregar más IAs gratis con herramientas\\guardar_llave.ps1 (Groq, NVIDIA, Gemini, Mistral) "
                         "o activar el modelo de tu PC (/nube respaldo si; usa RAM y CPU).")

    def chat(self, modelo: str, mensajes: list[dict], formato: Any = None, temperatura: float = 0.2,
             num_ctx: int = 8192, imagenes: list[bytes] | None = None) -> str:
        mensajes = [dict(m) for m in mensajes]
        if imagenes:
            for m in reversed(mensajes):
                if m.get("role") == "user":
                    m["images"] = [base64.b64encode(b).decode("ascii") for b in imagenes]
                    break
        return self.conversar(modelo, mensajes, formato=formato, opciones={"temperature": temperatura}).texto

    def embeber(self, modelo: str, textos: Iterable[str], lote: int = 32, dimensiones: int | None = None) -> list[list[float]]:
        return self.base.embeber(modelo, textos, lote, dimensiones)


def hoy_utc() -> str:
    import datetime as dt
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def tipo_de_limite(detalle: str) -> str:
    """Qué límite avisó un 429: "dia" (tope diario de la cuenta), "minuto" (por minuto) u "ocupado" (el proveedor del
    modelo gratis está saturado un momento). Solo el diario debe bloquear hasta mañana."""
    d = detalle.lower()
    if "per-day" in d or "per day" in d or "perday" in d or "daily" in d or "por día" in d:
        return "dia"
    if "per-min" in d or "per minute" in d or "por minuto" in d:
        return "minuto"
    return "ocupado"


def crear_motor_nube(config, abrir: Callable[..., Any] = urllib.request.urlopen, respaldo=None) -> MotorRotativo:
    """El motor que usa el asistente cuando config.motor es un proveedor de la nube ("openrouter" o "github")."""
    prov = P.de_config(config) or P.OPENROUTER
    token = P.llave(prov)
    sufijo = "" if prov is P.GITHUB else f"-{prov.clave}"
    catalogo = Catalogo(archivo=config.ruta("nube", f"catalogo{sufijo}.json"), abrir=abrir, proveedor=prov).cargar(token)
    limites = {m.id: max(1, int(m.tope()["por_dia"] * 0.95)) for m in catalogo.modelos.values()}
    # OpenRouter reinicia el tope a la medianoche UTC (las 18:00 en el centro de México): se cuenta con esa fecha
    cuota = CuotaDiaria(config.ruta("nube", f"cuota{sufijo}.json"), limites=limites, limite_por_defecto=45,
                        **({} if prov is P.GITHUB else {"hoy": hoy_utc}))
    base = MotorNube(cuota, catalogo, token=token, abrir=abrir, temperatura=config.temperatura, proveedor=prov)
    papeles: dict[str, str] = {}
    for papel in ("embeddings", "razonar", "vision", "codigo", "rapido", "general"):   # el general gana si se repite
        nombre = P.modelo_para(config, papel, prov)
        if nombre:
            papeles[nombre] = papel
    if respaldo is None and getattr(config, "respaldo_local", False):
        from ..motor.ollama import MotorOllama
        respaldo = MotorOllama(config.ollama_url, keep_alive=0, num_ctx=config.contexto_tokens)
    leer_ram = None
    if respaldo is not None and type(respaldo).__name__ == "MotorOllama":
        from ..nucleo.vigilante import ram_libre_gb
        leer_ram = ram_libre_gb
    rot = MotorRotativo(base, papeles, respaldo=respaldo, respaldo_modelo=config.modelo_rapido if respaldo else "",
                        leer_ram=leer_ram)
    if prov is P.OPENROUTER:
        from .extras import crear_extras
        rot.extras = crear_extras(config, abrir)
    return rot


class OtraOpinion:
    """Las IAs gratis trabajan en equipo: lo que hizo una lo revisa otra (otro proveedor, otro modelo).

    Un modelo suele no ver sus propios errores; otro distinto sí. No gasta consultas de más: la revisión ya existía,
    solo cambia quién la hace. Si no hay otro proveedor con consultas, revisa el mismo de siempre."""

    def __init__(self, rot: MotorRotativo):
        self.rot = rot
        self.quien = ""

    def __getattr__(self, nombre):
        return getattr(self.rot, nombre)

    def conversar(self, modelo: str, mensajes: list[dict], herramientas: list[dict] | None = None, **kw) -> Respuesta:
        hizo = self.rot.ultimo
        base = self.rot.base.proveedor.titulo
        propias = self.rot._restantes_propias()
        if hizo and hizo != base and propias != 0:
            self.quien = base
            try:
                return self.rot.base.conversar(modelo, mensajes, herramientas=herramientas, **kw)
            except ErrorPrivacidad:
                raise
            except ErrorNube:
                pass
        for extra in self.rot.extras:
            if extra.titulo == hizo or extra.restantes() <= 0:
                continue
            try:
                res = extra.conversar("general", mensajes, herramientas, **kw)
            except ErrorPrivacidad:
                raise
            except ErrorNube:
                continue
            self.quien = extra.titulo
            return res
        self.quien = hizo or base
        return self.rot.conversar(modelo, mensajes, herramientas, **kw)
