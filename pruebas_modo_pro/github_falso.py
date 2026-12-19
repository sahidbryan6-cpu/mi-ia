"""Un GitHub de mentira para las pruebas: GitHub Models (catálogo, chat y embeddings) y la API REST (repositorios,
contenidos y Git Data: blobs, árboles, commits y referencias). Se inyecta como `abrir` en lugar de urlopen."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import urllib.error
from email.message import Message
from urllib.parse import unquote, urlparse

CATALOGO = [
    {"id": "openai/gpt-4.1", "rate_limit_tier": "high", "capabilities": ["tool-calling", "streaming"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 1048576, "max_output_tokens": 32768}},
    {"id": "openai/gpt-4o", "rate_limit_tier": "high", "capabilities": ["tool-calling"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 131072, "max_output_tokens": 16384}},
    {"id": "deepseek/deepseek-v3-0324", "rate_limit_tier": "high", "capabilities": ["tool-calling"],
     "supported_input_modalities": ["text"], "limits": {"max_input_tokens": 128000, "max_output_tokens": 4096}},
    {"id": "openai/gpt-4.1-mini", "rate_limit_tier": "low", "capabilities": ["tool-calling"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 1048576, "max_output_tokens": 32768}},
    {"id": "openai/gpt-4o-mini", "rate_limit_tier": "low", "capabilities": ["tool-calling"],
     "supported_input_modalities": ["text", "image"], "limits": {"max_input_tokens": 131072, "max_output_tokens": 4096}},
    {"id": "meta/llama-3.3-70b-instruct", "rate_limit_tier": "high", "capabilities": [],
     "supported_input_modalities": ["text"], "limits": {"max_input_tokens": 128000, "max_output_tokens": 4096}},
    {"id": "openai/o4-mini", "rate_limit_tier": "custom", "capabilities": ["tool-calling", "reasoning"],
     "supported_input_modalities": ["text"], "limits": {"max_input_tokens": 200000, "max_output_tokens": 100000}},
    {"id": "openai/text-embedding-3-small", "rate_limit_tier": "embeddings", "capabilities": [],
     "supported_input_modalities": ["text"], "supported_output_modalities": ["embeddings"], "limits": {"max_input_tokens": 8191}},
]


def sha_git(datos: bytes) -> str:
    return hashlib.sha1(b"blob %d\x00" % len(datos) + datos).hexdigest()


class _Resp:
    def __init__(self, datos):
        self._b = json.dumps(datos).encode() if not isinstance(datos, bytes) else datos

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._b

    def __iter__(self):
        return iter(self._b.splitlines())


def _error(url: str, codigo: int, cuerpo: dict | str = "", cabeceras: dict | None = None):
    m = Message()
    for k, v in (cabeceras or {}).items():
        m[k] = v
    datos = (json.dumps(cuerpo) if isinstance(cuerpo, dict) else str(cuerpo)).encode()
    return urllib.error.HTTPError(url, codigo, "error", m, io.BytesIO(datos))


class GitHubFalso:
    def __init__(self, usuario: str = "ana-dev"):
        self.usuario = usuario
        self.guion: list[dict] = []          # respuestas del chat en orden
        self.peticiones: list[dict] = []     # cuerpos recibidos por el chat
        self.agotados: set[str] = set()      # modelos que responden 429 (cuota del día)
        self.por_minuto: dict[str, int] = {} # modelo → cuántas veces responde 429 con Retry-After corto
        self.sin_conexion = False
        self.forzar_413 = False
        self.token_invalido = False
        self.repos: dict[str, dict] = {}     # "dueño/nombre" → {"private", "archivos": {ruta: bytes}, "commits": n}
        self.objetos: dict[str, bytes] = {}
        self.arboles: dict[str, dict[str, str]] = {}
        self.commits: dict[str, str] = {}    # commit → árbol
        self.lanzados: list[tuple[str, str]] = []
        self.llamadas_rest: list[tuple[str, str]] = []

    # ------------------------------------------------------------------ guion del chat
    def responder(self, texto: str = "", herramientas: list[dict] | None = None, uso: tuple[int, int] = (120, 30)) -> "GitHubFalso":
        msg: dict = {"role": "assistant", "content": texto or None}
        if herramientas:
            msg["tool_calls"] = [{"id": f"c{i}", "type": "function",
                                  "function": {"name": h["nombre"], "arguments": json.dumps(h.get("argumentos", {}), ensure_ascii=False)}}
                                 for i, h in enumerate(herramientas)]
        self.guion.append({"choices": [{"message": msg, "finish_reason": "tool_calls" if herramientas else "stop"}],
                           "usage": {"prompt_tokens": uso[0], "completion_tokens": uso[1]}})
        return self

    # ------------------------------------------------------------------ repositorios
    def _repo_nuevo(self, nombre: str, privado: bool) -> dict:
        arbol = {"README.md": self._blob(b"# " + nombre.split("/")[-1].encode())}
        tid = self._arbol(arbol)
        cid = self._commit(tid)
        r = {"full_name": nombre, "private": privado, "default_branch": "main", "head": cid}
        self.repos[nombre] = r
        return r

    def _blob(self, datos: bytes) -> str:
        sha = sha_git(datos)
        self.objetos[sha] = datos
        return sha

    def _arbol(self, entradas: dict[str, str]) -> str:
        tid = hashlib.sha1(json.dumps(sorted(entradas.items())).encode()).hexdigest()
        self.arboles[tid] = dict(entradas)
        return tid

    def _commit(self, arbol: str) -> str:
        cid = hashlib.sha1(f"{arbol}{len(self.commits)}".encode()).hexdigest()
        self.commits[cid] = arbol
        return cid

    def archivos(self, repo: str) -> dict[str, bytes]:
        r = self.repos[repo]
        return {ruta: self.objetos[sha] for ruta, sha in self.arboles[self.commits[r["head"]]].items()}

    # ------------------------------------------------------------------ urlopen
    def __call__(self, req, timeout=0):
        url = req.full_url
        metodo = req.get_method()
        cuerpo = json.loads(req.data) if req.data else None
        if self.sin_conexion:
            raise urllib.error.URLError("sin red")
        if self.token_invalido and "Authorization" in req.headers:
            raise _error(url, 401, {"message": "Bad credentials"})
        u = urlparse(url)
        ruta = unquote(u.path)
        if u.netloc == "models.github.ai":
            return self._modelos(url, ruta, cuerpo)
        self.llamadas_rest.append((metodo, ruta))
        return self._rest(url, metodo, ruta, u.query, cuerpo)

    def _modelos(self, url, ruta, cuerpo):
        if ruta == "/catalog/models":
            return _Resp(CATALOGO)
        if ruta == "/inference/embeddings":
            return _Resp({"data": [{"index": i, "embedding": [float(len(t)), 1.0, 0.5]} for i, t in enumerate(cuerpo["input"])]})
        if ruta == "/inference/chat/completions":
            modelo = cuerpo["model"]
            self.peticiones.append(cuerpo)
            if self.por_minuto.get(modelo, 0) > 0:
                self.por_minuto[modelo] -= 1
                raise _error(url, 429, {"error": {"code": "RateLimitReached"}}, {"Retry-After": "1"})
            if modelo in self.agotados:
                raise _error(url, 429, {"error": {"code": "RateLimitReached", "message": "per day"}}, {"Retry-After": "40000"})
            if modelo not in {m["id"] for m in CATALOGO}:
                raise _error(url, 404, {"error": {"code": "unknown_model"}})
            if self.forzar_413 or len(json.dumps(cuerpo["messages"])) > 60000:
                raise _error(url, 413, {"error": {"code": "tokens_limit_reached"}})
            if not self.guion:
                return _Resp({"choices": [{"message": {"role": "assistant", "content": "(el guion se acabó)"}, "finish_reason": "stop"}]})
            return _Resp(self.guion.pop(0))
        raise _error(url, 404, "no existe")

    def _rest(self, url, metodo, ruta, query, cuerpo):
        p = ruta.strip("/").split("/")
        if ruta == "/user":
            return _Resp({"login": self.usuario})
        if ruta == "/user/repos" and metodo == "POST":
            nombre = f"{self.usuario}/{cuerpo['name']}"
            return _Resp(self._repo_nuevo(nombre, bool(cuerpo.get("private"))))
        if p[0] != "repos" or len(p) < 3:
            raise _error(url, 404, "no existe")
        repo = f"{p[1]}/{p[2]}"
        if repo not in self.repos:
            raise _error(url, 404, {"message": "Not Found"})
        r = self.repos[repo]
        resto = p[3:]
        if not resto:
            return _Resp({k: v for k, v in r.items() if k != "head"})
        if resto[:2] == ["git", "ref"] or resto[:2] == ["git", "refs"]:
            if metodo == "PATCH":
                r["head"] = cuerpo["sha"]
            return _Resp({"object": {"sha": r["head"]}})
        if resto[:2] == ["git", "commits"] and metodo == "GET":
            return _Resp({"sha": resto[2], "tree": {"sha": self.commits[resto[2]]}})
        if resto[:2] == ["git", "commits"] and metodo == "POST":
            return _Resp({"sha": self._commit(cuerpo["tree"])})
        if resto[:2] == ["git", "trees"] and metodo == "GET":
            return _Resp({"tree": [{"path": k, "type": "blob", "sha": v} for k, v in self.arboles[resto[2]].items()]})
        if resto[:2] == ["git", "trees"] and metodo == "POST":
            entradas = dict(self.arboles[cuerpo["base_tree"]])
            for e in cuerpo["tree"]:
                if e["sha"] is None:
                    entradas.pop(e["path"], None)
                else:
                    entradas[e["path"]] = e["sha"]
            return _Resp({"sha": self._arbol(entradas)})
        if resto[:2] == ["git", "blobs"] and metodo == "POST":
            return _Resp({"sha": self._blob(base64.b64decode(cuerpo["content"]))})
        if resto[:2] == ["git", "blobs"] and metodo == "GET":
            return _Resp({"content": base64.b64encode(self.objetos[resto[2]]).decode(), "encoding": "base64"})
        if resto[0] == "contents":
            archivo = "/".join(resto[1:])
            arbol = self.arboles[self.commits[r["head"]]]
            if metodo == "GET":
                if archivo in arbol:
                    return _Resp({"content": base64.b64encode(self.objetos[arbol[archivo]]).decode(), "sha": arbol[archivo], "type": "file"})
                hijos = sorted({k[len(archivo) + 1:].split("/")[0] for k in arbol if k.startswith(archivo + "/") or not archivo})
                if not hijos:
                    raise _error(url, 404, {"message": "Not Found"})
                pref = archivo + "/" if archivo else ""
                return _Resp([{"name": h, "type": "file" if pref + h in arbol else "dir", "sha": arbol.get(pref + h, "")} for h in hijos])
            if metodo == "PUT":
                if archivo in arbol and cuerpo.get("sha") != arbol[archivo]:
                    raise _error(url, 409, {"message": "sha no coincide"})
                nuevo = dict(arbol)
                nuevo[archivo] = self._blob(base64.b64decode(cuerpo["content"]))
                r["head"] = self._commit(self._arbol(nuevo))
                return _Resp({"content": {"sha": nuevo[archivo]}})
            if metodo == "DELETE":
                nuevo = dict(arbol)
                nuevo.pop(archivo, None)
                r["head"] = self._commit(self._arbol(nuevo))
                return _Resp({})
        if resto[:2] == ["actions", "workflows"] and resto[-1] == "dispatches":
            self.lanzados.append((repo, resto[2]))
            return _Resp(b"")
        if resto[:2] == ["actions", "workflows"] and resto[-1] == "runs":
            return _Resp({"workflow_runs": [{"status": "completed", "conclusion": "success", "created_at": "2026-12-18T10:00:00Z",
                                             "html_url": f"https://github.com/{repo}/actions/runs/1"}]})
        raise _error(url, 404, "no existe")
