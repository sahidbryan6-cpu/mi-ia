"""La página de la llave en un navegador de verdad (Chromium sin ventana): conectar con token, conversar en streaming,
contestar un permiso con PIN y ver la respuesta final. Se salta si Playwright no está instalado."""
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

from modo_pro.llave.servidor import Fichas, ServidorLlave  # noqa: E402

WEB = Path(__file__).resolve().parents[1] / "web_llave"   # en Mi IA, web/ es la página de chat; la de la llave va aparte


class _Asistente:
    def __init__(self):
        self.permisos = []

    def responder(self, mensaje, conversacion, al_evento, permitir, remoto, cancelar):
        al_evento("habilidad", {"nombre": "documento-word", "texto": "Uso la habilidad documento-word"})
        for t in ("Voy a ", "crear el ", "informe."):
            al_evento("texto", {"t": t})
        self.permisos.append(permitir({"texto": "ejecutar_comando: python -m pytest -q", "riesgo": "EJECUCION"}))
        return "Listo: informe.docx creado y revisado."


@pytest.fixture
def pagina(tmp_path):
    fichas = Fichas(tmp_path / "fichas.json")
    fichas.poner_pin("2468")
    token = fichas.crear_token("remoto")
    asistente = _Asistente()
    srv = ServidorLlave(asistente, fichas, WEB, puerto=0, ollama_vivo=lambda: True, segundos_permiso=20)
    srv.iniciar()
    with playwright.sync_playwright() as p:
        navegador = p.chromium.launch()
        pag = navegador.new_page(viewport={"width": 390, "height": 800})
        errores = []
        pag.on("pageerror", lambda e: errores.append(str(e)))
        pag.goto(srv.url + "/")
        yield pag, token, asistente, errores, tmp_path
        navegador.close()
    srv.detener()


def test_conversar_con_permiso_y_pin_desde_el_celular(pagina):
    pag, token, asistente, errores, carpeta = pagina
    pag.wait_for_selector("#estado-llave.conectada")
    assert pag.text_content("#estado-llave") == "Llave conectada"
    pag.click("#abrir-ajustes")
    pag.fill("#token", token)
    pag.click("#guardar-ajustes")
    pag.fill("#mensaje", "hazme el informe de la práctica")
    pag.keyboard.press("Enter")
    pag.wait_for_selector("#permiso[open]")
    assert "python -m pytest" in pag.text_content("#texto-permiso") and pag.is_visible("#pin")
    pag.fill("#pin", "1111")
    pag.click("#permiso-si")
    playwright.expect(pag.locator("#error-permiso")).to_contain_text("PIN")   # la página bloquea eval (CSP): se espera así
    pag.fill("#pin", "2468")
    pag.click("#permiso-si")
    playwright.expect(pag.locator(".mensaje.ia").last).to_have_text("Listo: informe.docx creado y revisado.")
    assert "Uso la habilidad documento-word" in pag.text_content("#conversacion")
    assert asistente.permisos == [True] and errores == []
    pag.screenshot(path=str(carpeta / "pagina.png"))


def test_sin_token_abre_ajustes(pagina):
    pag, *_ = pagina
    pag.wait_for_selector("#estado-llave.conectada")
    pag.fill("#mensaje", "hola")
    pag.keyboard.press("Enter")
    pag.wait_for_selector("#ajustes[open]")
