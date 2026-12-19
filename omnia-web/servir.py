"""Servidor estático mínimo para ÓMNIA web (solo biblioteca estándar, pocos MB de RAM).

    python servir.py            → http://localhost:8770/
    python servir.py 9000       → otro puerto

Es lo mismo que publica GitHub Pages: archivos estáticos. Mi IA también la sirve en
http://localhost:8765/omnia/, pero su servidor carga índices de varios GB.
"""
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PRIVADO = {"entrenamiento", "pruebas", "pruebas-e2e", "scripts", "proxy", ".github", "node_modules"}


class Manejador(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
        ".webmanifest": "application/manifest+json", ".json": "application/json",
        ".md": "text/markdown; charset=utf-8", ".txt": "text/plain; charset=utf-8", ".wgsl": "text/plain",
    }

    def send_head(self):
        primera = self.path.lstrip("/").split("/", 1)[0].split("?", 1)[0]
        if primera in PRIVADO or primera.endswith(".py"):
            self.send_error(404)
            return None
        return super().send_head()

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, *args):
        pass


class Servidor(ThreadingHTTPServer):
    # La cola por omisión (5) se llena cuando el navegador pide decenas de módulos a la vez y
    # Windows rechaza las conexiones sobrantes (ERR_CONNECTION_REFUSED): la página se queda a medias.
    request_queue_size = 128
    daemon_threads = True


def main():
    puerto = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    servidor = Servidor(("127.0.0.1", puerto), partial(Manejador, directory=str(RAIZ)))
    print(f"ÓMNIA en http://localhost:{puerto}/ (Ctrl+C para salir)", flush=True)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
