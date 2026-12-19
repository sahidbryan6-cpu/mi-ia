"""Programación profesional: revisión de seguridad, código de depuración olvidado, entradas y
plantillas de proyecto con pruebas desde el inicio.

Lo que Mi IA no hacía: probar su propio código, cuidar la seguridad (claves, SQL, RLS) y
trabajar en proyectos de varios archivos. Esto lo cubre junto con el ciclo de 5 fases.
"""
from __future__ import annotations

import re
from pathlib import Path

REGLAS_SEGURIDAD = [
    # (tipo, gravedad, expresión, problema, sugerencia, extensiones)
    ("secreto", "alta", r"""(?i)(api[_-]?key|secret|token|password|contrase(ñ|n)a)\s*[:=]\s*['"][^'"\s]{8,}['"]""",
     "clave o contraseña escrita en el código", "muévela a una variable de entorno o a un archivo .env fuera del repositorio", None),
    ("secreto", "alta", r"\b(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_\-]{30,})\b",
     "clave de API real en el código", "revócala en el servicio y usa una variable de entorno", None),
    ("sql", "alta", r"""(?i)(execute|query|raw)\s*\(\s*(f['"]|['"][^'"]*['"]\s*(\+|%)\s*\w)""",
     "consulta SQL armada con texto del usuario", "usa consultas parametrizadas (?, %s o $1)", {".py", ".js", ".ts", ".php"}),
    ("sql", "alta", r"""(?i)['"`]\s*(select|insert|update|delete)\b[^'"`]*\$\{""",
     "consulta SQL con plantilla de texto", "usa parámetros en lugar de ${...}", {".js", ".ts", ".mjs"}),
    ("eval", "alta", r"\b(eval|exec)\s*\(", "ejecuta texto como código", "evítalo; interpreta los datos con un formato seguro (JSON)", {".py", ".js", ".mjs", ".ts"}),
    ("xss", "alta", r"""\.innerHTML\s*\+?=(?!\s*(['"`])\s*\1)(?!\s*(['"])[^'"]*\2\s*;?\s*$)""", "innerHTML con datos variables (riesgo XSS)",
     "usa textContent o crea los elementos con createElement", {".js", ".mjs", ".ts", ".html", ".jsx", ".tsx"}),
    ("shell", "alta", r"subprocess\.\w+\([^)]*shell\s*=\s*True", "subprocess con shell=True", "pasa el comando como lista sin shell", {".py"}),
    ("tls", "alta", r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false", "desactiva la verificación TLS", "no la desactives; corrige el certificado", None),
    ("cors", "media", r"Access-Control-Allow-Origin['\"]?\s*[:,]\s*['\"]\*", "CORS abierto a cualquier origen", "limita a los dominios que usas", None),
    ("rls", "alta", r"(?i)disable\s+row\s+level\s+security|alter\s+table\s+\w+\s+disable\s+row", "desactiva RLS en la base de datos",
     "mantén RLS activo y crea políticas", {".sql"}),
    ("pickle", "media", r"pickle\.loads?\(", "pickle con datos externos puede ejecutar código", "usa JSON para datos de fuera", {".py"}),
    ("depuracion", "baja", r"^\s*(console\.log\(|debugger;|print\(\s*['\"]DEBUG|breakpoint\(\)|import pdb)", "código de depuración olvidado",
     "quítalo antes de entregar", {".py", ".js", ".mjs", ".ts", ".jsx", ".tsx"}),
]


def revisar_seguridad(rutas: list[str]) -> list[dict]:
    hallazgos = []
    for ruta in rutas:
        p = Path(ruta)
        if not p.is_file():
            continue
        texto = p.read_text(encoding="utf-8", errors="replace")
        for n, linea in enumerate(texto.splitlines(), 1):
            if len(linea) > 2000:
                continue
            for tipo, gravedad, rx, problema, sugerencia, exts in REGLAS_SEGURIDAD:
                if exts and p.suffix.lower() not in exts:
                    continue
                if re.search(rx, linea):
                    if tipo == "secreto" and re.search(r"(?i)(os\.environ|getenv|process\.env|example|ejemplo|xxx|<.*>)", linea):
                        continue
                    hallazgos.append({"archivo": p.name, "linea": n, "tipo": tipo, "gravedad": gravedad,
                                      "problema": problema, "sugerencia": sugerencia, "texto": linea.strip()[:160]})
    return hallazgos


CASOS_DE_ENTRADA = {
    "texto": ["", " ", "a" * 10000, "ñandú pingüino ÁÉÍÓÚ", "<script>alert(1)</script>", "' OR '1'='1", "😀🚀", "\n\t"],
    "numero": [0, -1, 1, 10**12, -10**12, 0.1 + 0.2, float("inf"), "12", None],
    "lista": [[], [1], list(range(10000)), [None], [[1, 2], [3]]],
    "archivo": ["no_existe.txt", "vacío.txt", "con espacios y acentos ñ.txt", "muy_grande.bin"],
}


def casos_de_entrada(tipo: str) -> list:
    """Entradas difíciles para probar: vacías, enormes, con acentos y maliciosas."""
    return list(CASOS_DE_ENTRADA.get(tipo, []))


PLANTILLAS = {
    "python": {
        "README.md": "# {nombre}\n\n{descripcion}\n\n## Uso\n\n```\npython -m {modulo}\n```\n\n## Pruebas\n\n```\npython -m pytest -q\n```\n",
        "{modulo}/__init__.py": '"""{descripcion}"""\n',
        "{modulo}/__main__.py": 'from .principal import main\n\nif __name__ == "__main__":\n    main()\n',
        "{modulo}/principal.py": 'def main() -> None:\n    print("Hola desde {nombre}")\n',
        "pruebas/test_principal.py": "from {modulo}.principal import main\n\n\ndef test_main_saluda(capsys):\n    main()\n    assert \"Hola\" in capsys.readouterr().out\n",
        ".gitignore": "__pycache__/\n.venv/\n.env\n*.pyc\n",
        ".env.example": "# Copia este archivo como .env y pon tus claves aquí (nunca subas .env)\n",
    },
    "web": {
        "index.html": ('<!doctype html>\n<html lang="es">\n<head>\n<meta charset="utf-8">\n'
                       '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{nombre}</title>\n'
                       '<link rel="stylesheet" href="estilos.css">\n</head>\n<body>\n<main>\n<h1>{nombre}</h1>\n<p>{descripcion}</p>\n'
                       '<button type="button" id="accion">Empezar</button>\n</main>\n<script type="module" src="app.js"></script>\n</body>\n</html>\n'),
        "estilos.css": (":root { color-scheme: light dark; --texto: #1a1a1a; --fondo: #ffffff; --acento: #0b5cad; }\n"
                        "@media (prefers-color-scheme: dark) { :root { --texto: #f2f2f2; --fondo: #121212; --acento: #6cb4ff; } }\n"
                        "body { font: 1rem/1.5 system-ui, sans-serif; color: var(--texto); background: var(--fondo); margin: 0; }\n"
                        "main { max-width: 42rem; margin: 0 auto; padding: 1.5rem; }\n"
                        "button { min-width: 44px; min-height: 44px; padding: .6rem 1.2rem; border-radius: .5rem; border: 2px solid var(--acento);\n"
                        "  background: var(--acento); color: var(--fondo); font: inherit; cursor: pointer; }\n"
                        "button:focus-visible { outline: 3px solid var(--texto); outline-offset: 3px; }\n"),
        "app.js": ('export function saludo(nombre) {\n  const limpio = String(nombre ?? "").trim();\n'
                   '  return limpio ? `Hola, ${limpio}` : "Hola";\n}\n\n'
                   'document.getElementById("accion")?.addEventListener("click", () => {\n'
                   '  const p = document.createElement("p");\n  p.textContent = saludo("");\n  document.querySelector("main").append(p);\n});\n'),
        "app.test.mjs": ('import test from "node:test";\nimport assert from "node:assert/strict";\n\n'
                         'globalThis.document = { getElementById: () => null };\nconst { saludo } = await import("./app.js");\n\n'
                         'test("saludo sin nombre", () => assert.equal(saludo(""), "Hola"));\n'
                         'test("saludo con nombre y espacios", () => assert.equal(saludo("  Ana "), "Hola, Ana"));\n'),
    },
}


def crear_proyecto(tipo: str, destino: str | Path, nombre: str, descripcion: str = "") -> list[str]:
    """Crea un proyecto mínimo con pruebas desde el primer día. No sobrescribe nada existente."""
    if tipo not in PLANTILLAS:
        raise ValueError(f"Tipos disponibles: {', '.join(PLANTILLAS)}")
    destino = Path(destino)
    modulo = re.sub(r"\W+", "_", nombre.lower()).strip("_") or "proyecto"
    creados = []
    for ruta, contenido in PLANTILLAS[tipo].items():
        p = destino / ruta.format(modulo=modulo)
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(contenido.replace("{nombre}", nombre).replace("{descripcion}", descripcion or nombre)
                     .replace("{modulo}", modulo), encoding="utf-8")
        creados.append(p.relative_to(destino).as_posix())
    return creados
