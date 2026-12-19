"""Estudio de diseño experto (versión 7): plantillas, escenas de Blender renderizadas de verdad (si hay Blender o bpy),
medición y corrección de renders, crítico, 3D web en Chromium real, piezas para impresión 3D y diseño gráfico 2D."""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from modo_pro.estudio import escena as E
from modo_pro.estudio import grafico2d as G
from modo_pro.estudio import impresion3d as I
from modo_pro.estudio import presets as P
from modo_pro.estudio.blender import buscar_blender, renderizar
from modo_pro.estudio.critico import criticar_local, criticar_nube
from modo_pro.estudio.medir import caja_sujeto, contraste_wcag, medir
from modo_pro.estudio.revision_render import Calificacion, calificar, corregir, producir

HAY_BLENDER = bool(buscar_blender())


# ---------------------------------------------------------------------------- plantillas
def test_plantillas_completas_y_conversiones():
    assert {"estudio_tres_puntos", "producto_suave", "dramatica", "joyeria", "exterior_dia", "interior_dia", "neon"} <= set(P.LUCES)
    for nombre, plantilla in P.LUCES.items():
        assert plantilla["descripcion"] and plantilla["luces"], nombre
    assert P.hex_a_rgb("#ffffff") == (1.0, 1.0, 1.0) and P.hex_a_rgb("#000") == (0.0, 0.0, 0.0)
    assert P.hex_a_rgb("#808080")[0] == pytest.approx(0.2159, abs=1e-3)          # sRGB → lineal
    calida, fria = P.kelvin_a_rgb(3200), P.kelvin_a_rgb(8000)
    assert calida[0] > calida[2] and fria[2] > fria[0]
    for m in P.MATERIALES.values():
        assert 0 <= m.get("roughness", 0.5) <= 1 and m.get("metallic", 0) in (0, 0.6, 1.0)
    assert "Materiales:" in P.catalogo() and len(P.catalogo()) < 3000


def test_escena_valida_y_errores_claros(tmp_path):
    assert E.validar(E.ejemplo_producto()) == []
    malo = {"objetos": [{"tipo": "dragon"}, {"tipo": "primitiva", "forma": "hexagono"},
                        {"tipo": "revolucion", "perfil": [[0, 0]]}, {"tipo": "importar", "ruta": str(tmp_path / "x.glb")},
                        {"tipo": "primitiva", "material": {"preset": "kriptonita"}}],
            "luces": "disco", "camara": {"angulo": "de_lado", "lente": "ojo_de_pez"}, "render": {"calidad": "8k", "formato": "redondo"},
            "fondo": {"tipo": "selva"}, "principal": "nadie"}
    problemas = " | ".join(E.validar(malo))
    for esperado in ("tipo 'dragon'", "forma 'hexagono'", "'perfil' debe ser", "no existe el archivo", "kriptonita",
                     "luces 'disco'", "Lente 'ojo_de_pez'", "Ángulo 'de_lado'", "Calidad '8k'", "Formato 'redondo'",
                     "Fondo 'selva'", "'principal' (nadie)"):
        assert esperado in problemas, esperado
    with pytest.raises(E.ErrorEscena):
        E.resolver(malo)


def test_resolver_convierte_plantillas_en_numeros():
    r = E.resolver(E.ejemplo_producto())
    assert r["camara"]["lente"] == 100 and r["camara"]["acimut"] == 35
    assert (r["render"]["ancho"], r["render"]["alto"]) == (768, 960) and r["render"]["look"] == "AgX - Medium High Contrast"
    assert len(r["luces"]) == 3 and r["luces"][0]["w_base"] == P.POTENCIA_BASE_W and len(r["luces"][0]["rgb"]) == 3
    assert r["objetos"][0]["material"]["transmission"] == 1.0 and r["objetos"][1]["material"]["roughness"] == 0.55
    s = E.script(r, "/tmp/a.png", "/tmp/a.json")
    assert s.startswith("SPEC = __import__('json').loads(") and "def construir_y_renderizar" in s
    compile(s, "escena", "exec")


# ---------------------------------------------------------------------------- medir y calificar
def _imagen(tmp_path, nombre, fondo, sujeto, ruido=0.0, tam=(200, 200)):
    a = np.full((*tam, 3), fondo, dtype=np.float32)
    a[60:140, 70:130] = sujeto
    if ruido:
        a += np.random.default_rng(1).normal(0, ruido, a.shape)
    ruta = tmp_path / nombre
    Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).save(ruta)
    return ruta


def test_medir_imagenes(tmp_path):
    caja = (70, 60, 130, 140)
    quemada = medir(_imagen(tmp_path, "q.png", 1.0, 1.0), caja)
    assert quemada.quemado > 0.9 and quemada.separacion < 0.01
    buena = medir(_imagen(tmp_path, "b.png", 0.92, 0.35), caja)
    assert 0.3 < buena.sujeto_media < 0.4 and buena.separacion > 0.5 and buena.ruido < 0.005
    ruidosa = medir(_imagen(tmp_path, "r.png", 0.9, 0.4, ruido=0.08), caja)
    assert ruidosa.ruido > 0.02
    assert contraste_wcag((1, 1, 1), (0, 0, 0)) == 21.0
    assert caja_sujeto({"izquierda": 0.25, "derecha": 0.25, "abajo": 0.1, "arriba": 0.1}, 200, 100) == (50, 10, 150, 90)


def test_calificar_y_corregir_con_numeros(tmp_path):
    spec = E.ejemplo_producto()
    caja = (70, 60, 130, 140)
    informe = {"en_cuadro": {"izquierda": 0.01, "derecha": 0.3, "arriba": 0.2, "abajo": 0.2, "ocupacion": 0.3, "dentro": True}}
    cal = calificar(medir(_imagen(tmp_path, "q.png", 1.0, 0.99), caja), informe, spec)
    aspectos = {p.aspecto for p in cal.problemas}
    assert {"exposición", "encuadre", "separación"} <= aspectos and not cal.aprobado
    nuevo = corregir(spec, cal)
    assert nuevo["intensidad"] < 1.0 and nuevo["camara"]["llenado"] < spec["camara"]["llenado"]
    assert nuevo["fondo"]["color"] != spec["fondo"]["color"] and spec["fondo"]["color"] == "#f2f2f2"   # el original no cambia
    oscura = calificar(medir(_imagen(tmp_path, "o.png", 0.9, 0.05), caja), {"en_cuadro": {}}, spec)
    assert corregir(spec, oscura)["intensidad"] > 1.0
    afuera = calificar(medir(_imagen(tmp_path, "b.png", 0.92, 0.35), caja), {"en_cuadro": {**informe["en_cuadro"], "dentro": False}}, spec)
    assert any(p.gravedad == "alta" and p.aspecto == "encuadre" for p in afuera.problemas)
    ruido = calificar(medir(_imagen(tmp_path, "r.png", 0.9, 0.4, ruido=0.08), caja), {"en_cuadro": {}}, spec)
    assert corregir(spec, ruido)["render"]["muestras"] == 2 * P.CALIDADES["borrador"]["muestras"]
    assert "Rúbrica de render" in cal.texto()


# ---------------------------------------------------------------------------- Blender de verdad
@pytest.mark.skipif(not HAY_BLENDER, reason="sin Blender ni bpy")
def test_render_real_con_informe_y_blend(tmp_path):
    spec = E.ejemplo_producto()
    spec["render"]["calidad"] = "prueba"
    r = renderizar(spec, tmp_path / "botella.png")
    assert r.ok, r.error + r.salida
    assert Image.open(r.png).size == (256, 320) and Path(r.blend).exists()
    c = r.informe["en_cuadro"]
    assert c["dentro"] and 0.15 < c["ocupacion"] < 0.8 and abs(c["centro"][0] - 0.5) < 0.05
    assert [l["rol"] for l in r.informe["luces"]] == ["cenital", "tira_izquierda", "tira_derecha"]
    assert r.informe["caja_principal"]["dimensiones"][2] == pytest.approx(0.23, abs=0.002)
    assert "% del cuadro" in r.resumen()


@pytest.mark.skipif(not HAY_BLENDER, reason="sin Blender ni bpy")
def test_texto3d_tercios_y_fondo_transparente(tmp_path):
    spec = {"objetos": [{"tipo": "texto3d", "texto": "FORJA", "material": {"preset": "oro"}}], "luces": "dramatica",
            "camara": {"angulo": "frente", "encuadre": "tercio_izquierdo", "lente": "normal_50"},
            "fondo": {"tipo": "transparente"}, "render": {"calidad": "prueba", "formato": "horizontal"}}
    r = renderizar(spec, tmp_path / "logo.png")
    assert r.ok, r.error
    img = Image.open(r.png)
    assert img.mode == "RGBA" and np.asarray(img)[..., 3].min() == 0          # hay transparencia
    assert r.informe["en_cuadro"]["centro"][0] < 0.45                          # quedó en el tercio izquierdo


@pytest.mark.skipif(not HAY_BLENDER, reason="sin Blender ni bpy")
def test_error_de_blender_llega_como_mensaje(tmp_path):
    malo = tmp_path / "roto.stl"
    malo.write_bytes(b"no es un stl")
    r = renderizar({"objetos": [{"tipo": "importar", "ruta": str(malo)}], "render": {"calidad": "prueba"}}, tmp_path / "x.png")
    assert not r.ok and r.error


@pytest.mark.skipif(not HAY_BLENDER, reason="sin Blender ni bpy")
def test_producir_con_rondas_de_correccion(tmp_path):
    spec = E.ejemplo_producto()
    spec["intensidad"] = 6.0                                   # empezamos quemados a propósito
    spec["render"]["lado_mayor"] = 200
    res = producir(spec, tmp_path / "final.png", rondas=3, calidad_prueba="prueba", calidad_final="prueba")
    assert res.ok and len(res.rondas) >= 2
    assert any(p.aspecto == "exposición" for p in res.rondas[0].calificacion.problemas)
    assert res.spec_final["intensidad"] < 6.0 and Path(res.final.blend).exists()
    assert "Ronda 1:" in res.texto() and "Final:" in res.texto()


def test_sin_blender_lo_dice(tmp_path, monkeypatch):
    from modo_pro.estudio import blender
    monkeypatch.setattr(blender, "buscar_blender", lambda preferida="": [])
    r = blender.renderizar(E.ejemplo_producto(), tmp_path / "a.png")
    assert not r.ok and "blender.org" in r.error


# ---------------------------------------------------------------------------- crítico
class _MotorVision:
    def __init__(self):
        self.pedidos = []

    def chat(self, modelo, mensajes, formato=None, temperatura=0.2, imagenes=None, **kw):
        self.pedidos.append((modelo, mensajes, imagenes))
        return json.dumps({"puntaje": 72, "resumen": "Buena base; falta contorno.",
                           "observaciones": [{"aspecto": "luz", "gravedad": "media", "que": "no se separa del fondo",
                                              "como": "sube la luz de contorno 30 %"}]})


def test_critico_local_y_nube(tmp_path):
    img = _imagen(tmp_path, "r.png", 0.9, 0.3)
    motor = _MotorVision()
    c = criticar_local(motor, "qwen3.5:9b", img, "botella de producto", medidas="exposición 0.3")
    assert c.puntaje == 72 and "sube la luz de contorno 30 %" in c.texto() and motor.pedidos[0][2][0][:2] == b"\xff\xd8"
    assert "exposición 0.3" in motor.pedidos[0][1][1]["content"]
    assert "no hay modelo con visión" in criticar_local(motor, "", img, "x").texto()

    class _Nube:
        def conversar(self, modelo, mensajes, temperatura=0.3, max_tokens=900, imagenes=None):
            from modo_pro.motor.ollama import Respuesta
            assert imagenes and len(imagenes[0]) > 100
            return Respuesta(texto='{"puntaje": 88, "resumen": "Profesional.", "observaciones": []}', modelo="nube: openai/gpt-4.1")
    n = criticar_nube(_Nube(), "openai/gpt-4.1", img, "botella")
    assert n.puntaje == 88 and n.quien == "nube: openai/gpt-4.1"


def test_nube_manda_imagenes_en_partes(tmp_path):
    from modo_pro.motor.nube import ClienteGitHubModels, CuotaDiaria

    class _Resp:
        def __init__(self, d):
            self.d = d

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self.d).encode()
    enviados = []

    def abrir(req, timeout=0):
        enviados.append(json.loads(req.data))
        return _Resp({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": {}})
    c = ClienteGitHubModels(CuotaDiaria(tmp_path / "c.json"), token="t", abrir=abrir)
    c.conversar("openai/gpt-4.1", [{"role": "user", "content": "critica"}], imagenes=[b"\x89PNG\r\n\x1a\nxxxx"])
    partes = enviados[0]["messages"][-1]["content"]
    assert partes[0] == {"type": "text", "text": "critica"} and partes[1]["image_url"]["url"].startswith("data:image/png;base64,")


# ---------------------------------------------------------------------------- 3D web
def test_web3d_genera_pagina_que_funciona_sin_internet(tmp_path):
    from modo_pro.estudio import web3d as W
    spec = {"titulo": "Botella <FORJA>", "objetos": [
        {"tipo": "revolucion", "perfil": [[0, 0], [0.034, 0], [0.036, 0.16], [0.014, 0.205], [0.014, 0.23], [0, 0.23]],
         "material": {"preset": "aluminio_anodizado", "color": "#15803d"}},
        {"tipo": "primitiva", "forma": "cilindro", "tamano": [0.03, 0.03, 0.02], "posicion": [0, 0, 0.23], "material": "plastico_mate"}],
        "luces": "producto_suave", "autogiro": False}
    assert W.validar({"objetos": [{"tipo": "importar", "ruta": "a.fbx"}]})[0].startswith("Objeto 1: en la web solo")
    html = W.generar(spec, tmp_path / "web").read_text(encoding="utf-8")
    assert "./vendor/three/build/three.module.js" in html and "<FORJA>" not in html and "prefers-reduced-motion" not in html
    assert (tmp_path / "web" / "vendor" / "three" / "LICENSE").exists()
    js = (tmp_path / "web" / "escena.js").read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in js and "AgXToneMapping" in js and "window.__miIA" in js
    assert "cdn.jsdelivr.net/npm/three@0.187.0" in W.generar(spec, tmp_path / "cdn", cdn=True).read_text(encoding="utf-8")
    pytest.importorskip("playwright.sync_api")
    r = W.revisar(tmp_path / "web")
    assert r.ok, r.texto()
    assert r.triangulos > 1000 and r.llamadas >= 2 and Path(r.captura).exists()


# ---------------------------------------------------------------------------- impresión 3D
def test_plantillas_scad_validan_medidas():
    assert I.validar("caja_con_tapa", {"pared": 0.8})[0].startswith("'pared' = 0.8 mm es muy delgado")
    assert any("holgura" in p for p in I.validar("caja_con_tapa", {"holgura": 1.0}))
    assert any("no es un parámetro" in p for p in I.validar("gancho_pared", {"color": 3}))
    assert any("comillas" in p for p in I.validar("placa_con_texto", {"texto": 'di "hola"'}))
    assert I.validar("dragon", {})[0].startswith("No existe la plantilla")
    for nombre in I.PLANTILLAS:
        codigo = I.scad(nombre, {})
        assert codigo.startswith("// Generado por Mi IA") and codigo.count("{") == codigo.count("}"), nombre
    assert 'text("FORJA"' in I.scad("placa_con_texto", {}) and "holgura = 0.3" in I.scad("caja_con_tapa", {})


def test_revisar_stl(tmp_path):
    I.escribir_stl(I.caja_stl(40, 30, 20), tmp_path / "caja.stl")
    r = I.revisar_stl(tmp_path / "caja.stl")
    assert r.ok and r.hermetica and r.dimensiones == (40.0, 30.0, 20.0) and r.volumen_cm3 == pytest.approx(24.0)
    assert r.gramos_aprox == pytest.approx(24 * 1.24 * 0.35, abs=0.1) and "Lista para imprimir" in r.texto()
    I.escribir_stl(I.caja_stl(40, 30, 20, abierta=True), tmp_path / "abierta.stl")
    r = I.revisar_stl(tmp_path / "abierta.stl")
    assert not r.hermetica and r.aristas_abiertas == 4 and any("aristas abiertas" in p for p in r.problemas)
    I.escribir_stl(I.caja_stl(300, 30, 20), tmp_path / "grande.stl")
    assert any("no cabe" in p for p in I.revisar_stl(tmp_path / "grande.stl").problemas)
    # voladizo: una caja flotando a 10 mm de la cama
    flotante = I.caja_stl(20, 20, 5) + np.array([0, 0, 10.0])
    I.escribir_stl(np.concatenate([I.caja_stl(5, 5, 15), flotante]), tmp_path / "t.stl")
    assert any("voladizo" in p for p in I.revisar_stl(tmp_path / "t.stl").problemas)
    texto = tmp_path / "texto.stl"
    tri = I.caja_stl(10, 10, 10)
    texto.write_text("solid a\n" + "".join("facet normal 0 0 0\nouter loop\n" + "".join(f"vertex {x} {y} {z}\n" for x, y, z in t) +
                                           "endloop\nendfacet\n" for t in tri) + "endsolid a\n")
    assert I.revisar_stl(texto).hermetica


def test_openscad_falso_y_sin_openscad(tmp_path):
    falso = tmp_path / "openscad.py"
    # OpenSCAD de mentira: recibe "-o salida entrada" y copia la entrada (un STL) a la salida
    falso.write_text("import sys, shutil\nshutil.copy(sys.argv[3], sys.argv[2])\n")
    I.escribir_stl(I.caja_stl(10, 10, 10), tmp_path / "fuente.stl")
    if os.name == "nt":  # en Windows un guion #!/bin/sh no se ejecuta: se usa un .cmd
        lanzador = tmp_path / "openscad.cmd"
        lanzador.write_text(f'@"{sys.executable}" "{falso}" %*\n')
    else:
        lanzador = tmp_path / "openscad"
        lanzador.write_text(f"#!/bin/sh\n{sys.executable} {falso} \"$@\"\n")
        lanzador.chmod(0o755)
    scad = tmp_path / "pieza.scad"
    scad.write_text(I.scad("organizador", {}))
    ok, _ = I.a_stl(tmp_path / "fuente.stl", tmp_path / "salida.stl", openscad=str(lanzador))
    assert ok and I.revisar_stl(tmp_path / "salida.stl").hermetica
    if not I.buscar_openscad():
        ok, msg = I.a_stl(scad, tmp_path / "x.stl")
        assert not ok and "openscad.org" in msg


# ---------------------------------------------------------------------------- 2D
MARCA = {"nombre": "FORJA", "primario": "#15803d", "secundario": "#facc15", "fondo": "#0b0f0c", "texto": "#f9fafb"}


@pytest.mark.parametrize("plantilla,formato,contenido", [
    ("evento", "post", {"etiqueta": "Reto", "titulo": "Competencia FORJA 2027", "datos": ["Sábado 20", "8:00 a. m."], "llamado": "Inscríbete"}),
    ("dato", "historia", {"numero": "62", "titulo": "equipos por subred /26", "texto": "2^6 − 2 = 62", "llamado": "Ver más"}),
    ("cita", "post", {"titulo": "La disciplina vence al talento.", "autor": "Anónimo"}),
    ("anuncio", "banner", {"titulo": "Inscripciones abiertas", "texto": "Primer mes con 30 % de descuento", "llamado": "Ven hoy"}),
    ("producto", "post", {"titulo": "Proteína FORJA", "precio": "$499", "llamado": "Comprar"}),
])
def test_disenos_2d_pasan_su_rubrica(tmp_path, plantilla, formato, contenido):
    d, rutas = G.disenar({"formato": formato, "plantilla": plantilla, "marca": MARCA, "contenido": contenido}, tmp_path / plantilla)
    r = G.revisar(d, rutas, formato)
    assert r.aprobado, r.texto()
    assert Image.open(rutas["png"]).size == G.FORMATOS_2D[formato]
    assert Path(rutas["pdf"]).read_bytes()[:4] == b"%PDF" and b"<svg" in Path(rutas["svg"]).read_bytes()[:400]


def test_rubrica_2d_atrapa_errores(tmp_path):
    with pytest.raises(ValueError, match="no se lee bien"):
        G.disenar({"marca": {**MARCA, "texto": "#1a1a1a"}, "contenido": {"titulo": "x"}}, tmp_path / "a")
    largo = {"titulo": "palabra " * 60, "texto": "más " * 80}
    d, rutas = G.disenar({"formato": "post", "plantilla": "anuncio", "marca": MARCA, "contenido": largo}, tmp_path / "b")
    r = G.revisar(d, rutas, "post")
    assert not r.aprobado and any("no cupo" in p for p in r.problemas) and any("demasiado texto" in p for p in r.problemas)
    assert G.color_legible("#15803d", "#0b0f0c") != "#15803d" and G.color_legible("#ffffff", "#000000") == "#ffffff"
    assert contraste_wcag(G._rgb(G.color_legible("#15803d", "#0b0f0c")), G._rgb("#0b0f0c")) >= 4.5
    with pytest.raises(ValueError, match="Formato"):
        G.disenar({"formato": "valla"}, tmp_path / "c")


def test_el_espacio_libre_del_cartel_no_queda_vacio(tmp_path):
    pytest.importorskip("cairocffi")
    from modo_pro.estudio.grafico2d import disenar, revisar
    spec = {"formato": "post", "plantilla": "evento",
            "marca": {"nombre": "ITSOEH", "primario": "#1f3a5f", "secundario": "#f5b700", "fondo": "#0f1b2d", "texto": "#f5f7fa"},
            "contenido": {"etiqueta": "Feria de ciencias", "titulo": "ITSOEH 2026", "datos": ["Mixquiahuala, Hidalgo"],
                          "llamado": "Participa"}}
    d, rutas = disenar(spec, tmp_path / "cartel")
    rev = revisar(d, rutas, "post")
    assert not any("hueco" in p for p in rev.problemas) and rev.puntaje >= 95
    spec["contenido"]["decoracion"] = False                 # se puede apagar: entonces la rúbrica avisa del hueco
    d2, rutas2 = disenar(spec, tmp_path / "simple")
    assert any("hueco" in p for p in revisar(d2, rutas2, "post").problemas)
