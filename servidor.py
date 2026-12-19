"""Servidor de Mi IA (solo biblioteca estándar). Abre http://localhost:8765

Rutas:
  GET  /                  la página (carpeta web/)
  GET  /api/estado        qué piezas están listas
  GET  /omnia/            ÓMNIA v3, edición web (carpeta omnia-web/): IA en el navegador
  GET  /archivos/<id>     un archivo subido o creado (?descargar=1 para bajarlo)
  POST /api/subir         {"nombre": "...", "datos": "<base64>"} → datos del archivo guardado
  POST /api/chat          {"mensaje", "tema", "adjuntos": [ids], "contexto": {...}} → eventos SSE
  POST /modo_pro/iniciar  {"comando": "/pro …", "proyecto"?} → {"id_tarea"}  (modo profesional)
  GET  /modo_pro/estado/<id>?desde=N → avance, preguntas de permiso, informe
  POST /modo_pro/responder {"id_tarea", "id_pregunta", "si", "confirmacion"}
  POST /asistente/permiso  {"id", "si", "confirmacion"} → contesta un permiso del asistente v7 (diálogo en la página)
"""
import base64
import binascii
import json
import mimetypes
import sys
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

import config
from mi_ia import archivos
from mi_ia.cerebro import Cerebro
from mi_ia import modo_pro_web
from mi_ia.nube_web import cargar_token_de_windows

cargar_token_de_windows()   # versión 8: si guardaste el token con setx, se usa sin reiniciar la sesión de Windows

WEB = config.RAIZ / "web"
OMNIA = config.RAIZ / "omnia-web"
# Carpetas de ÓMNIA que son del constructor, no de la página: no se sirven.
OMNIA_PRIVADO = {"entrenamiento", "pruebas", "pruebas-e2e", "scripts", "proxy", ".github", "node_modules"}
TIPOS_EXTRA = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
               ".webmanifest": "application/manifest+json", ".wgsl": "text/plain", ".md": "text/markdown",
               ".json": "application/json", ".bin": "application/octet-stream"}
MAX_CHAT = 50_000_000  # sin límite práctico (uso personal)
MAX_SUBIDA = int(config.MAX_SUBIDA_MB * 1024 * 1024 * 1.4) + 1000  # base64 ocupa ~4/3
CLAVES_CONTEXTO = ("ultima_imagen", "ultima_generacion", "ultimo_archivo")
MAX_DESCARTE = 4 * 1024 * 1024  # al rechazar un POST se lee y se tira el cuerpo (si no, Windows corta con RST)

print("Cargando Mi IA…", flush=True)
inicio = time.time()
CEREBRO = Cerebro()
print(f"Listo en {time.time() - inicio:.1f} s · {CEREBRO.estado}", flush=True)
PUENTE = modo_pro_web.PuenteMiIA()


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silencio en la consola
        pass

    def _json(self, codigo: int, datos: dict):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _enviar(self, datos: bytes, tipo: str, extra: dict | None = None):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def _descartar_cuerpo(self) -> None:
        largo = int(self.headers.get("Content-Length", 0) or 0)
        if largo > MAX_DESCARTE:
            self.close_connection = True
            return
        while largo > 0:
            leido = self.rfile.read(min(largo, 65536))
            if not leido:
                break
            largo -= len(leido)

    def _origen_ok(self) -> bool:
        if modo_pro_web.origen_permitido(self.headers.get("Origin"), self.headers.get("Host"), config.PUERTO):
            return True
        if self.command == "POST":
            self._descartar_cuerpo()
        self._json(403, {"error": "Origen no permitido"})
        return False

    def do_GET(self):
        url = urlparse(self.path)
        if url.path.startswith("/modo_pro/estado/"):
            if not self._origen_ok():
                return None
            desde = parse_qs(url.query).get("desde", ["0"])[0]
            return self._json(200, PUENTE.estado(url.path.rsplit("/", 1)[1], int(desde) if desde.isdigit() else 0))
        if url.path == "/api/estado":
            CEREBRO.recargar_ojos()
            if config.USAR_V7:
                CEREBRO.asistente.reintentar()  # si Ollama estaba cerrado al arrancar, se vuelve a intentar
                CEREBRO.estado["asistente"] = CEREBRO.asistente.estado()
            return self._json(200, CEREBRO.estado)
        if url.path == "/api/telemetria":
            from mi_ia import telemetria
            return self._json(200, telemetria.actual())
        if url.path.startswith("/archivos/"):
            return self._archivo(url)
        if url.path == "/omnia":
            self.send_response(301)
            self.send_header("Location", "/omnia/")
            self.end_headers()
            return None
        if url.path.startswith("/omnia/"):
            return self._omnia(url.path.removeprefix("/omnia/"))
        ruta = (WEB / (url.path.lstrip("/") or "index.html")).resolve()
        if not ruta.is_relative_to(WEB) or not ruta.is_file():
            return self._json(404, {"error": "No encontrado"})
        tipo = (mimetypes.guess_type(ruta.name)[0] or "text/plain") + "; charset=utf-8"
        self._enviar(ruta.read_bytes(), tipo, {"Cache-Control": "no-cache"})

    def _omnia(self, relativa: str):
        """Sirve la página estática de ÓMNIA con los tipos MIME que exigen los módulos y WebAssembly."""
        relativa = relativa or "index.html"
        ruta = (OMNIA / relativa).resolve()
        primera = relativa.split("/", 1)[0]
        if primera in OMNIA_PRIVADO or not ruta.is_relative_to(OMNIA) or not ruta.is_file():
            return self._json(404, {"error": "No encontrado"})
        tipo = TIPOS_EXTRA.get(ruta.suffix) or mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        if tipo.startswith("text/") or tipo in {"application/json", "application/manifest+json"}:
            tipo += "; charset=utf-8"
        self._enviar(ruta.read_bytes(), tipo, {"Cache-Control": "no-cache"})

    def _archivo(self, url):
        id_ = url.path.removeprefix("/archivos/")
        ruta = archivos.ruta_de(id_)
        if ruta is None:
            return self._json(404, {"error": "Archivo no encontrado"})
        nombre = archivos.meta(id_).get("nombre", id_)
        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        if tipo in {"text/html", "image/svg+xml"}:  # nunca se ejecuta HTML subido dentro de la página
            tipo = "text/plain"
        modo = "attachment" if parse_qs(url.query).get("descargar") else "inline"
        cabeceras = {"Content-Disposition": f"{modo}; filename*=UTF-8''{quote(nombre)}",
                     "Cache-Control": "private, max-age=3600", "Content-Security-Policy": "sandbox"}
        self._enviar(ruta.read_bytes(), tipo, cabeceras)

    def _leer_json(self, maximo: int):
        largo = int(self.headers.get("Content-Length", 0))
        if largo <= 0 or largo > maximo:
            self._descartar_cuerpo()
            raise ValueError("Mensaje vacío o demasiado grande")
        datos = json.loads(self.rfile.read(largo))
        if not isinstance(datos, dict):
            raise ValueError("JSON inválido")
        return datos

    def do_POST(self):
        if not self._origen_ok():  # ninguna otra página puede mandar mensajes ni tareas a Mi IA
            return None
        if self.path.startswith("/modo_pro/"):
            return self._modo_pro()
        if self.path == "/asistente/permiso":
            return self._permiso_asistente()
        if self.path == "/api/subir":
            return self._subir()
        if self.path != "/api/chat":
            self._descartar_cuerpo()
            return self._json(404, {"error": "No encontrado"})
        try:
            datos = self._leer_json(MAX_CHAT)
            mensaje = str(datos.get("mensaje", ""))
            tema = str(datos["tema"])[:200] if datos.get("tema") else None
            adjuntos = [str(a) for a in datos.get("adjuntos") or []]
            historial = [{"rol": str(m.get("rol")), "texto": str(m.get("texto", ""))} for m in datos.get("historial") or [] if isinstance(m, dict)]
            conversacion = str(datos.get("conversacion") or "")[:64] or None
            ctx = datos.get("contexto") or {}
            contexto = {k: str(ctx[k])[:500] for k in CLAVES_CONTEXTO if isinstance(ctx, dict) and ctx.get(k)}
        except (ValueError, AttributeError, TypeError) as e:
            return self._json(400, {"error": str(e)})

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            for evento in CEREBRO.responder(mensaje, tema, adjuntos, contexto, historial, conversacion):
                self.wfile.write(f"data: {json.dumps(evento, ensure_ascii=False)}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass  # el usuario cerró la página o pulsó detener
        except Exception as e:  # noqa: BLE001
            for evento in ({"tipo": "error", "mensaje": f"Error interno: {e}"}, {"tipo": "fin"}):
                self.wfile.write(f"data: {json.dumps(evento, ensure_ascii=False)}\n\n".encode())

    def _modo_pro(self):
        try:
            datos = self._leer_json(100_000)
            if self.path == "/modo_pro/iniciar":
                comando = str(datos.get("comando", "")).strip()
                if modo_pro_web.comando_de(comando) not in modo_pro_web.COMANDOS_CON_PERMISOS:
                    raise ValueError("Comando no válido para el modo profesional")
                modo_pro_web.validar_comando(comando, PUENTE.config)
                carpeta = modo_pro_web.carpeta_proyecto(datos.get("proyecto"), PUENTE.config)
                return self._json(200, PUENTE.iniciar_comando(comando, carpeta))
            if self.path == "/modo_pro/responder":
                return self._json(200, PUENTE.responder(str(datos["id_tarea"]), str(datos["id_pregunta"]),
                                                        bool(datos.get("si")), str(datos.get("confirmacion", ""))))
        except (ValueError, KeyError, TypeError) as e:
            return self._json(400, {"error": str(e)})
        return self._json(404, {"error": "No encontrado"})

    def _permiso_asistente(self):
        try:
            datos = self._leer_json(10_000)
            r = CEREBRO.asistente.responder_permiso(str(datos["id"]), bool(datos.get("si")), str(datos.get("confirmacion", "")))
        except (ValueError, KeyError, TypeError) as e:
            return self._json(400, {"error": str(e)})
        return self._json(200 if r["ok"] else 409, r)

    def _subir(self):
        try:
            datos = self._leer_json(MAX_SUBIDA)
            contenido = base64.b64decode(str(datos.get("datos", "")).split(",")[-1], validate=True)
            meta = archivos.guardar(str(datos.get("nombre", "archivo")), contenido)
        except (ValueError, binascii.Error, TypeError) as e:
            return self._json(400, {"error": str(e)})
        self._json(200, meta)


def main():
    servidor = ThreadingHTTPServer(("127.0.0.1", config.PUERTO), Manejador)
    url = f"http://localhost:{config.PUERTO}"
    print(f"Mi IA funcionando en {url} (Ctrl+C para salir)", flush=True)
    if "--sin-navegador" not in sys.argv:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("Hasta luego.")


if __name__ == "__main__":
    main()
