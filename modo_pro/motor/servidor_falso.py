"""Un Ollama de mentira para probar Mi IA sin descargar modelos ni tener GPU.

Habla el mismo idioma que Ollama (/api/chat en streaming NDJSON, /api/show, /api/embed, /api/tags,
/api/ps, /api/version) y responde según un guion que escribe la prueba:

    with OllamaFalso() as o:
        o.responder("Hola, ¿en qué te ayudo?")
        o.responder(herramientas=[{"nombre": "leer_archivo", "argumentos": {"ruta": "a.txt"}}])
        motor = MotorOllama(o.url)
        ...
        assert o.pedidos[-1]["cuerpo"]["think"] is False

También sirve para ver qué le está mandando Mi IA a Ollama: `o.pedidos` guarda cada petición.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

CAPACIDADES_POR_DEFECTO = {
    "qwen3.5:9b": ["completion", "tools", "thinking", "vision"],
    "qwen3.5:4b": ["completion", "tools", "thinking", "vision"],
    "qwen3.5:2b": ["completion", "tools", "thinking", "vision"],
    "qwen2.5:7b": ["completion", "tools"],
    "qwen2.5-coder:7b": ["completion", "tools"],
    "qwen3-embedding:0.6b": ["embedding"],
}


def vector_falso(texto: str, dims: int = 32) -> list[float]:
    """Embedding determinista: textos con palabras en común quedan cerca (suficiente para probar búsquedas)."""
    v = [0.0] * dims
    for palabra in re.findall(r"\w+", texto.lower()):
        h = int(hashlib.md5(palabra.encode()).hexdigest(), 16)
        v[h % dims] += 1.0 if (h >> 8) % 2 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class OllamaFalso:
    def __init__(self, capacidades: dict[str, list[str]] | None = None, contexto: int = 262144, trozos: int = 3):
        self.capacidades = dict(capacidades or CAPACIDADES_POR_DEFECTO)
        self.contexto = contexto
        self.trozos = trozos
        self.guion: list[dict | Callable[[dict], dict]] = []
        self.pedidos: list[dict] = []
        self.caido = False
        self._srv: ThreadingHTTPServer | None = None
        self.url = ""

    # ------------------------------------------------------------------ guion
    def responder(self, texto: str = "", pensamiento: str = "", herramientas: list[dict] | None = None,
                  motivo: str = "stop") -> "OllamaFalso":
        self.guion.append({"texto": texto, "pensamiento": pensamiento, "herramientas": herramientas or [], "motivo": motivo})
        return self

    def responder_con(self, funcion: Callable[[dict], dict]) -> "OllamaFalso":
        """La respuesta se calcula con el cuerpo de la petición (por ejemplo, para leer el `format`)."""
        self.guion.append(funcion)
        return self

    def chats(self) -> list[dict]:
        return [p["cuerpo"] for p in self.pedidos if p["ruta"] == "/api/chat" and p["cuerpo"].get("messages")]

    # ------------------------------------------------------------------ servidor
    def __enter__(self) -> "OllamaFalso":
        self.iniciar()
        return self

    def __exit__(self, *a) -> None:
        self.detener()

    def iniciar(self) -> str:
        falso = self

        class Manejador(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _enviar(self, codigo: int, cuerpo: Any) -> None:
                datos = json.dumps(cuerpo).encode("utf-8")
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(datos)))
                self.end_headers()
                self.wfile.write(datos)

            def do_GET(self):
                falso.pedidos.append({"ruta": self.path, "cuerpo": {}})
                if falso.caido:
                    return self._enviar(503, {"error": "caído"})
                if self.path == "/api/version":
                    return self._enviar(200, {"version": "0.40.17"})
                if self.path == "/api/tags":
                    return self._enviar(200, {"models": [{"name": n, "model": n} for n in falso.capacidades]})
                if self.path == "/api/ps":
                    return self._enviar(200, {"models": []})
                self._enviar(404, {"error": "no existe"})

            def do_POST(self):
                largo = int(self.headers.get("Content-Length") or 0)
                cuerpo = json.loads(self.rfile.read(largo) or b"{}")
                falso.pedidos.append({"ruta": self.path, "cuerpo": cuerpo})
                if falso.caido:
                    return self._enviar(503, {"error": "caído"})
                modelo = cuerpo.get("model", "")
                if modelo and modelo not in falso.capacidades:
                    return self._enviar(404, {"error": f"model '{modelo}' not found"})
                if self.path == "/api/show":
                    familia = modelo.split(":")[0].replace(".", "")
                    return self._enviar(200, {"capabilities": falso.capacidades[modelo],
                                              "model_info": {f"{familia}.context_length": falso.contexto},
                                              "details": {"family": familia, "parameter_size": "9B", "quantization_level": "Q4_K_M"}})
                if self.path == "/api/embed":
                    entrada = cuerpo.get("input", [])
                    entrada = [entrada] if isinstance(entrada, str) else entrada
                    return self._enviar(200, {"model": modelo, "embeddings": [vector_falso(t) for t in entrada]})
                if self.path == "/api/chat":
                    return self._chat(cuerpo)
                self._enviar(404, {"error": "no existe"})

            def _chat(self, cuerpo: dict) -> None:
                if not cuerpo.get("messages"):
                    return self._enviar(200, {"model": cuerpo.get("model"), "done": True, "done_reason": "load"})
                paso = falso.guion.pop(0) if falso.guion else {"texto": "(el guion se acabó)"}
                if callable(paso):
                    paso = paso(cuerpo)
                entrada = sum(len(str(m.get("content", "")).split()) for m in cuerpo["messages"])
                trozos_texto = _partir(paso.get("texto", ""), falso.trozos)
                trozos_pensar = _partir(paso.get("pensamiento", ""), falso.trozos)
                llamadas = [{"function": {"index": i, "name": h["nombre"], "arguments": h.get("argumentos", {})}}
                            for i, h in enumerate(paso.get("herramientas", []))]
                final = {"model": cuerpo["model"], "done": True, "done_reason": paso.get("motivo", "stop"),
                         "total_duration": 2_000_000_000, "load_duration": 100_000_000,
                         "prompt_eval_count": entrada, "prompt_eval_cached_count": max(0, entrada // 2),
                         "eval_count": len(paso.get("texto", "").split()) or 1, "eval_duration": 1_000_000_000,
                         "message": {"role": "assistant", "content": ""}}
                if cuerpo.get("stream", True) is False:
                    final["message"] = {"role": "assistant", "content": paso.get("texto", ""),
                                        "thinking": paso.get("pensamiento", ""), "tool_calls": llamadas}
                    return self._enviar(200, final)
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                lineas = [{"message": {"role": "assistant", "content": "", "thinking": t}, "done": False} for t in trozos_pensar]
                lineas += [{"message": {"role": "assistant", "content": t}, "done": False} for t in trozos_texto]
                if llamadas:
                    lineas.append({"message": {"role": "assistant", "content": "", "tool_calls": llamadas}, "done": False})
                lineas.append(final)
                for l in lineas:
                    self.wfile.write((json.dumps(l) + "\n").encode("utf-8"))
                    self.wfile.flush()

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
        self.url = f"http://127.0.0.1:{self._srv.server_address[1]}"
        threading.Thread(target=self._srv.serve_forever, daemon=True).start()
        return self.url

    def detener(self) -> None:
        if self._srv:
            self._srv.shutdown()
            self._srv.server_close()
            self._srv = None


def _partir(texto: str, n: int) -> list[str]:
    if not texto:
        return []
    palabras = re.findall(r"\S+\s*", texto)
    paso = max(1, math.ceil(len(palabras) / max(1, n)))
    return ["".join(palabras[i:i + paso]) for i in range(0, len(palabras), paso)]
