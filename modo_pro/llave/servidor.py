"""El servidor de la llave: la única puerta hacia Mi IA (Ollama nunca se expone).

Escucha en 127.0.0.1:8765. El túnel (Tailscale o Cloudflare) apunta aquí.

Seguridad:
- Tokens: uno "local" (la página abierta en la PC) y uno "remoto" (el celular). Solo se guarda su huella SHA-256;
  el token se muestra una sola vez al crearlo. Comparación en tiempo constante.
- PIN: acciones de riesgo (ejecutar, publicar, enviar, borrar, instalar) pedidas con el token remoto necesitan el PIN.
  5 intentos fallidos bloquean el PIN 15 minutos. El PIN se guarda con scrypt.
- Límites: 60 peticiones por minuto por token, cuerpos de máximo 256 KB.
- CORS solo para las páginas de la lista (por ejemplo, tu ÓMNIA en GitHub Pages).
- /salud no pide token y no revela nada privado: solo dice si la llave está conectada.
- Encabezados de seguridad en todas las respuestas.

Respuestas en streaming (SSE): POST /api/conversar devuelve eventos `texto`, `estado`, `herramienta`, `resultado`,
`permiso` (una pregunta que la página debe contestar con POST /api/permiso) y `fin`.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import secrets
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

VERSION = "9.0"
RIESGOS_CON_PIN = {"EJECUCION", "RED", "EXTERNO", "IRREVERSIBLE"}
ARCHIVOS_WEB = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/estilo.css": "estilo.css"}
TIPOS_WEB = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
MAX_CUERPO = 256 * 1024
MAX_DESCARTE = 8 * MAX_CUERPO   # lo que se lee para tirarlo antes de rechazar (más grande: se cierra la conexión)


def _h(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


class Fichas:
    """Tokens y PIN, guardados como huellas en .mi_ia/llave/fichas.json."""

    def __init__(self, archivo: str | Path, reloj: Callable[[], float] = time.time):
        self.archivo = Path(archivo)
        self.reloj = reloj
        self._candado = threading.Lock()

    def _leer(self) -> dict:
        try:
            return json.loads(self.archivo.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _guardar(self, d: dict) -> None:
        self.archivo.parent.mkdir(parents=True, exist_ok=True)
        self.archivo.write_text(json.dumps(d), encoding="utf-8")

    def crear_token(self, tipo: str) -> str:
        if tipo not in ("local", "remoto"):
            raise ValueError("tipo de token: local o remoto")
        token = secrets.token_urlsafe(32)
        with self._candado:
            d = self._leer()
            d[tipo] = _h(token)
            self._guardar(d)
        return token

    def tipo_de(self, token: str) -> str | None:
        if not token:
            return None
        d, h = self._leer(), _h(token)
        for tipo in ("local", "remoto"):
            if d.get(tipo) and hmac.compare_digest(d[tipo], h):
                return tipo
        return None

    def poner_pin(self, pin: str) -> None:
        if not (pin.isdigit() and 4 <= len(pin) <= 8):
            raise ValueError("El PIN debe tener de 4 a 8 números.")
        sal = secrets.token_hex(16)
        with self._candado:
            d = self._leer()
            d["pin"] = {"sal": sal, "hash": hashlib.scrypt(pin.encode(), salt=bytes.fromhex(sal), n=2 ** 14, r=8, p=1).hex()}
            d["intentos"], d["bloqueado_hasta"] = 0, 0
            self._guardar(d)

    def tiene_pin(self) -> bool:
        return bool(self._leer().get("pin"))

    def verificar_pin(self, pin: str) -> tuple[bool, str]:
        with self._candado:
            d = self._leer()
            if not d.get("pin"):
                return False, "Todavía no hay PIN. Créalo en la PC con /llave pin."
            if d.get("bloqueado_hasta", 0) > self.reloj():
                minutos = int((d["bloqueado_hasta"] - self.reloj()) / 60) + 1
                return False, f"PIN bloqueado por demasiados intentos. Espera {minutos} minutos."
            calculado = hashlib.scrypt(str(pin).encode(), salt=bytes.fromhex(d["pin"]["sal"]), n=2 ** 14, r=8, p=1).hex()
            if hmac.compare_digest(calculado, d["pin"]["hash"]):
                d["intentos"] = 0
                self._guardar(d)
                return True, ""
            d["intentos"] = int(d.get("intentos", 0)) + 1
            if d["intentos"] >= 5:
                d["bloqueado_hasta"], d["intentos"] = self.reloj() + 15 * 60, 0
            self._guardar(d)
            return False, "PIN incorrecto."


@dataclass
class _Pendiente:
    texto: str
    riesgo: str
    necesita_pin: bool
    listo: threading.Event = field(default_factory=threading.Event)
    respuesta: bool = False


class ServidorLlave:
    def __init__(self, asistente, fichas: Fichas, carpeta_web: str | Path | None = None, puerto: int = 8765,
                 origenes: list[str] | None = None, estado: Callable[[], dict] | None = None,
                 ollama_vivo: Callable[[], bool] = lambda: False, segundos_permiso: float = 300.0,
                 limite_por_minuto: int = 60, host: str = "127.0.0.1"):
        self.asistente = asistente
        self.fichas = fichas
        raiz = Path(__file__).resolve().parent.parent.parent
        # En Mi IA, web/ es la página de chat (servidor.py); la página de la llave vive en web_llave/
        self.web = Path(carpeta_web) if carpeta_web else (raiz / "web_llave" if (raiz / "web_llave").is_dir() else raiz / "web")
        self.puerto = puerto
        self.host = host
        self.origenes = set(origenes or [])
        self.estado_extra = estado or (lambda: {})
        self.ollama_vivo = ollama_vivo
        self.segundos_permiso = segundos_permiso
        self.limite = limite_por_minuto
        self.pendientes: dict[str, _Pendiente] = {}
        self.turno = threading.Lock()   # un pedido a la vez
        self._uso: dict[str, deque] = {}
        self._srv: ThreadingHTTPServer | None = None
        self.url = ""

    # ------------------------------------------------------------------ permisos por la página
    def preguntar(self, texto: str, riesgo: str, remoto: bool, emitir: Callable[[str, dict], None]) -> bool:
        id_ = uuid.uuid4().hex[:10]
        p = _Pendiente(texto, riesgo, remoto and riesgo in RIESGOS_CON_PIN)
        self.pendientes[id_] = p
        emitir("permiso", {"id": id_, "texto": texto, "riesgo": riesgo, "necesita_pin": p.necesita_pin,
                           "segundos": int(self.segundos_permiso)})
        p.listo.wait(self.segundos_permiso)   # sin respuesta = NO
        self.pendientes.pop(id_, None)
        return p.respuesta

    def responder_permiso(self, id_: str, si: bool, pin: str = "") -> tuple[int, dict]:
        p = self.pendientes.get(id_)
        if not p:
            return 404, {"error": "Esa pregunta ya no está pendiente (se contestó o se venció)."}
        if si and p.necesita_pin:
            ok, motivo = self.fichas.verificar_pin(pin)
            if not ok:
                return 403, {"error": motivo}
        p.respuesta = bool(si)
        p.listo.set()
        return 200, {"ok": True}

    # ------------------------------------------------------------------ límites
    def _permitido_por_minuto(self, clave: str) -> bool:
        ahora = time.monotonic()
        cola = self._uso.setdefault(clave, deque())
        while cola and ahora - cola[0] > 60:
            cola.popleft()
        if len(cola) >= self.limite:
            return False
        cola.append(ahora)
        return True

    # ------------------------------------------------------------------ servidor
    def iniciar(self) -> str:
        servidor = self

        class Manejador(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _cabeceras_comunes(self):
                origen = self.headers.get("Origin", "")
                if origen and origen in servidor.origenes:
                    self.send_header("Access-Control-Allow-Origin", origen)
                    self.send_header("Vary", "Origin")
                    self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Cache-Control", "no-store")

            def _json(self, codigo: int, datos: dict):
                cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self._cabeceras_comunes()
                self.end_headers()
                self.wfile.write(cuerpo)

            def _token(self) -> tuple[str | None, str]:
                auth = self.headers.get("Authorization", "")
                token = auth[7:].strip() if auth.startswith("Bearer ") else ""
                return servidor.fichas.tipo_de(token), token

            def _autorizado(self) -> str | None:
                tipo, token = self._token()
                if not tipo:
                    self._json(401, {"error": "Falta un token válido. Créalo en la PC con /llave token."})
                    return None
                if not servidor._permitido_por_minuto(_h(token)):
                    self._json(429, {"error": "Demasiadas peticiones; espera un minuto."})
                    return None
                return tipo

            def _cuerpo(self) -> dict | None:
                largo = int(self.headers.get("Content-Length") or 0)
                if largo > MAX_CUERPO:
                    self._descartar_cuerpo()
                    self._json(413, {"error": "El mensaje es demasiado grande."})
                    return None
                try:
                    return json.loads(self.rfile.read(largo) or b"{}")
                except json.JSONDecodeError:
                    self._json(400, {"error": "El cuerpo no es JSON."})
                    return None

            def do_OPTIONS(self):
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self._cabeceras_comunes()
                self.end_headers()

            def do_GET(self):
                ruta = self.path.split("?")[0]
                if ruta == "/salud":
                    return self._json(200, {"llave": "conectada", "version": VERSION, "ollama": bool(servidor.ollama_vivo())})
                if ruta in ARCHIVOS_WEB:
                    archivo = servidor.web / ARCHIVOS_WEB[ruta]
                    if not archivo.is_file():
                        return self._json(404, {"error": "No está la página (carpeta web)."})
                    cuerpo = archivo.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", TIPOS_WEB[archivo.suffix])
                    self.send_header("Content-Length", str(len(cuerpo)))
                    self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self' https: http://127.0.0.1:* http://localhost:*; "
                                                                "img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'")
                    self._cabeceras_comunes()
                    self.end_headers()
                    return self.wfile.write(cuerpo)
                if ruta == "/api/estado":
                    tipo = self._autorizado()
                    if tipo:
                        self._json(200, {"llave": "conectada", "acceso": tipo, "pin": servidor.fichas.tiene_pin(),
                                         "ollama": bool(servidor.ollama_vivo()), **servidor.estado_extra()})
                    return
                self._json(404, {"error": "No existe."})

            def _descartar_cuerpo(self) -> None:
                # Antes de rechazar un POST hay que leer su cuerpo: si no, Windows cierra la conexión con RST
                # y el cliente ve "conexión reiniciada" en lugar del 401/404. Si es enorme, se cierra sin leerlo.
                largo = int(self.headers.get("Content-Length") or 0)
                if 0 < largo <= MAX_DESCARTE:
                    while largo > 0:
                        leido = self.rfile.read(min(largo, 65536))
                        if not leido:
                            break
                        largo -= len(leido)
                elif largo > MAX_DESCARTE:
                    self.close_connection = True

            def do_POST(self):
                ruta = self.path.split("?")[0]
                if ruta not in ("/api/conversar", "/api/permiso"):
                    self._descartar_cuerpo()
                    return self._json(404, {"error": "No existe."})
                tipo, _ = self._token()
                if not tipo:
                    self._descartar_cuerpo()
                tipo = self._autorizado()
                if not tipo:
                    return
                cuerpo = self._cuerpo()
                if cuerpo is None:
                    return
                if ruta == "/api/permiso":
                    codigo, datos = servidor.responder_permiso(str(cuerpo.get("id", "")), bool(cuerpo.get("si")), str(cuerpo.get("pin", "")))
                    return self._json(codigo, datos)
                mensaje = str(cuerpo.get("mensaje", "")).strip()
                if not mensaje:
                    return self._json(400, {"error": "Falta el mensaje."})
                self._conversar(mensaje, str(cuerpo.get("conversacion", "principal"))[:40], remoto=(tipo == "remoto"))

            def _conversar(self, mensaje: str, conversacion: str, remoto: bool):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Connection", "close")
                self._cabeceras_comunes()
                self.end_headers()
                self.close_connection = True
                cortado = {"si": False}
                candado = threading.Lock()

                def emitir(evento: str, datos: dict) -> None:
                    if cortado["si"]:
                        return
                    linea = f"event: {evento}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n".encode("utf-8")
                    try:
                        with candado:
                            self.wfile.write(linea)
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        cortado["si"] = True   # la página se cerró: se cancela el trabajo

                def permitir(solicitud: dict) -> bool:
                    return servidor.preguntar(str(solicitud.get("texto", "")), str(solicitud.get("riesgo", "")), remoto, emitir)

                # Un pedido a la vez: el asistente y Ollama (un modelo en la RAM de una laptop) no se comparten bien.
                if not servidor.turno.acquire(blocking=False):
                    emitir("estado", {"texto": "Mi IA está terminando otro pedido; el tuyo sigue en cuanto acabe."})
                    servidor.turno.acquire()
                try:
                    final = servidor.asistente.responder(mensaje, conversacion=conversacion, al_evento=emitir,
                                                         permitir=permitir, remoto=remoto, cancelar=lambda: cortado["si"])
                    emitir("fin", {"texto": final if isinstance(final, str) else str(final)})
                except Exception as e:   # el error llega a la página, no se queda colgada
                    emitir("error", {"error": f"{type(e).__name__}: {e}"})
                finally:
                    servidor.turno.release()

        self._srv = ThreadingHTTPServer((self.host, self.puerto), Manejador)
        self._srv.daemon_threads = True
        self.puerto = self._srv.server_address[1]
        self.url = f"http://{self.host}:{self.puerto}"
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return self.url

    def detener(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None


def main(argv: list[str] | None = None) -> int:
    """python -m modo_pro.llave.servidor  → arranca Mi IA para la página (y el túnel)."""
    from ..asistente import Asistente
    from ..nucleo.config import Config
    a = argparse.ArgumentParser(prog="python -m modo_pro.llave.servidor")
    a.add_argument("--puerto", type=int, default=8765)
    a.add_argument("--origen", action="append", default=[], help="página permitida (por ejemplo https://usuario.github.io)")
    a.add_argument("--token-nuevo", choices=["local", "remoto"], help="crea un token, lo muestra una vez y sale")
    args = a.parse_args(argv)
    config = Config.cargar()
    fichas = Fichas(config.ruta("llave", "fichas.json"))
    if args.token_nuevo:
        print(f"Token {args.token_nuevo} (cópialo ahora; no se vuelve a mostrar):\n{fichas.crear_token(args.token_nuevo)}")
        return 0
    asistente = Asistente.desde_config(config)
    srv = ServidorLlave(asistente, fichas, puerto=args.puerto, origenes=args.origen + list(config.origenes_web) + [f"http://127.0.0.1:{args.puerto}"],
                        estado=asistente.estado, ollama_vivo=asistente.motor.disponible)
    print(f"Mi IA escuchando en {srv.iniciar()} (solo en esta PC; el túnel apunta aquí). Ctrl+C para salir.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        srv.detener()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
