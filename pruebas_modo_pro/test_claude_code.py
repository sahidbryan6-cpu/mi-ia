"""Archivos para Claude Code (versión 9): CLAUDE.md, reglas, habilidades del proyecto y permisos."""
import json
import re
from pathlib import Path

from modo_pro.nube.repositorio import motivo_rechazo

RAIZ = Path(__file__).resolve().parents[1]
CLAUDE = RAIZ / ".claude"
HABILIDADES = ["probar", "diagnostico", "instalar-mi-ia", "publicar-seguro", "nueva-version", "liberar-ram", "cerrar-sesion"]
REGLAS = ["forma-de-trabajar", "seguridad", "windows", "comunicacion", "nube-github", "pruebas", "mente"]


def frontmatter(texto: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", texto, re.S)
    assert m, "falta el frontmatter"
    datos = {}
    for linea in m.group(1).splitlines():
        if ":" in linea and not linea.startswith(" "):
            k, v = linea.split(":", 1)
            datos[k.strip()] = v.strip()
    return datos


def test_claude_md_corto_y_con_lo_esencial():
    texto = (RAIZ / "CLAUDE.md").read_text(encoding="utf-8")
    assert len(texto.splitlines()) < 200                          # lo recomendado para que Claude lo siga bien
    for imprescindible in ["MI_IA_GITHUB_TOKEN", "tailscale funnel", "OLLAMA_HOST=0.0.0.0", "python -m pytest -q pruebas",
                           "CLAUDE.local.md", "Pregunta antes de", "No uses GitHub Actions ni Codespaces", "PowerShell"]:
        assert imprescindible in texto, imprescindible
    for ref in re.findall(r"^@(\S+)", texto, re.M):               # las importaciones apuntan a archivos que existen
        assert (RAIZ / ref).is_file(), ref
    for cmd in re.findall(r"`/([a-z-]+)", texto):
        if cmd in HABILIDADES:
            assert (CLAUDE / "skills" / cmd / "SKILL.md").is_file()


def test_reglas_presentes_y_con_rutas_validas():
    for nombre in REGLAS:
        texto = (CLAUDE / "rules" / f"{nombre}.md").read_text(encoding="utf-8")
        assert texto.strip() and len(texto.splitlines()) < 80
        if texto.startswith("---"):
            assert "paths:" in texto                                  # regla que solo aplica a ciertas carpetas
            for patron in re.findall(r'^\s+- "([^"]+)"', texto, re.M):
                base = patron.split("*")[0].rstrip("/")
                assert (RAIZ / base).exists(), patron


def test_habilidades_del_proyecto_bien_formadas():
    for nombre in HABILIDADES:
        texto = (CLAUDE / "skills" / nombre / "SKILL.md").read_text(encoding="utf-8")
        fm = frontmatter(texto)
        assert fm["name"] == nombre and re.fullmatch(r"[a-z0-9-]{1,64}", nombre)
        assert 20 <= len(fm["description"]) <= 1024
        assert fm.get("disable-model-invocation") == "true"          # las corre el usuario con /nombre, no solas
    publicar = (CLAUDE / "skills" / "publicar-seguro" / "SKILL.md").read_text(encoding="utf-8")
    assert publicar.index("modo_pro.nube.repositorio") < publicar.index("git push")    # guardia antes del push
    assert "git add -A" in publicar and "nunca" in publicar


def test_permisos_validos_y_prudentes():
    ajustes = json.loads((CLAUDE / "settings.json").read_text(encoding="utf-8"))
    p = ajustes["permissions"]
    patron = re.compile(r"^(Bash|PowerShell|Read|Edit|Write|WebFetch)\(.+\)$")
    for lista in ("allow", "ask", "deny"):
        assert all(patron.match(r) for r in p[lista]), lista
    assert "Read(**/llave.bin)" in p["deny"] and "Read(**/.env)" in p["deny"]
    assert "Bash(tailscale funnel *)" in p["deny"] and "Bash(git push --force *)" in p["deny"]
    assert "Bash(git push *)" in p["ask"] and "Bash(pip install *)" in p["ask"] and "Bash(setx *)" in p["ask"]
    for herramienta in ("Bash", "PowerShell"):                   # en Windows Claude Code puede usar cualquiera de las dos
        assert f"{herramienta}(git push *)" in p["ask"] and f"{herramienta}(tailscale funnel *)" in p["deny"]
    assert not set(p["allow"]) & set(p["ask"] + p["deny"])
    assert not any("push" in r or "install" in r or "rm " in r for r in p["allow"])


def test_nada_personal_y_la_guardia_los_deja_publicar():
    archivos = [RAIZ / "CLAUDE.md", RAIZ / "CLAUDE.local.ejemplo.md"] + sorted(x for x in CLAUDE.rglob("*") if x.is_file())
    for a in archivos:
        texto = a.read_text(encoding="utf-8")
        assert not re.search(r"\d{10}|@[\w-]+\.edu\.mx|ghp_|github_pat_", texto), a
        assert motivo_rechazo(str(a.relative_to(RAIZ)).replace("\\", "/"), texto.encode("utf-8"), []) == "", a


def test_la_memoria_privada_no_se_sube():
    for ruta in ["CLAUDE.local.md", "docs/CLAUDE.local.md", ".claude/settings.local.json", "lecciones.json", "datos/mente/episodios.jsonl"]:
        assert motivo_rechazo(ruta, b"hola", []), ruta
    assert motivo_rechazo("modo_pro/mente/mente.py", b"x = 1\n", []) == ""     # el código de la mente sí es público
    ignorados = (RAIZ / "plantilla_repo" / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "CLAUDE.local.md" in ignorados and ".claude/settings.local.json" in ignorados and "mente/" not in ignorados


def test_la_entrega_incluye_los_archivos_de_claude():
    import importlib.util
    import pytest
    if not (RAIZ / "herramientas" / "construir_entrega.py").is_file():
        pytest.skip("esta copia no trae la herramienta que arma la entrega (solo existe en el paquete original)")
    spec = importlib.util.spec_from_file_location("construir", RAIZ / "herramientas" / "construir_entrega.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert {"CLAUDE.md", "CLAUDE.local.ejemplo.md", ".claude"} <= set(m.INCLUIR) and m.VERSION == "9.0.0"
    rutas = {str(p.relative_to(RAIZ)).replace("\\", "/") for p in m.archivos()}
    assert ".claude/settings.json" in rutas and ".claude/skills/probar/SKILL.md" in rutas and "pruebas/test_mente.py" in rutas
