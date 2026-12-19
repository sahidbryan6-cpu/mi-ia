"""Puente entre el chat de Mi IA y el asistente v7: traducción de eventos, permisos desde la página,
cancelación, archivos creados y enrutado de pedidos."""
import threading
import time

import pytest

from mi_ia import archivos, asistente_web as aw
from mi_ia.cerebro import FORMATO_MI_IA, PIDE_OFFICE
from mi_ia.texto import normalizar


class _Enrutador:
    general, rapido = "qwen3.5:9b", "qwen3.5:2b"


class _AsistenteFalso:
    """Habla como modo_pro.asistente.Asistente: eventos (tipo, datos), permitir(dict) -> bool, texto final."""

    def __init__(self, pedir_permiso=False, riesgo="ESCRITURA", falla=None):
        self.turno = threading.Lock()
        self.enrutador = _Enrutador()
        self.pedir_permiso, self.riesgo, self.falla = pedir_permiso, riesgo, falla
        self.permitido = None
        self.cancelado = False
        self.conversacion = None

    def responder(self, mensaje, conversacion="principal", al_evento=None, permitir=None, remoto=False, cancelar=None):
        self.conversacion = conversacion
        if self.falla:
            raise self.falla
        al_evento("habilidad", {"nombre": "documento-word", "texto": "Uso la habilidad documento-word"})
        al_evento("plan", {"pasos": [], "texto": "☐ 1. Investigar\n☐ 2. Escribir"})
        al_evento("texto", {"t": "Hola "})
        al_evento("texto", {"t": "mundo"})
        al_evento("resultado", {"nombre": "calcular", "ok": True, "resumen": "200"})
        if self.pedir_permiso:
            self.permitido = permitir({"texto": "escribir_archivo: ruta=nota.txt", "riesgo": self.riesgo})
            self.cancelado = bool(cancelar and cancelar())
        al_evento("revision", {"texto": "Todo en orden.", "aprobado": True})
        return "Hola mundo.\n\n✓ Comprobado"


def _todos(gen, contestar=None):
    eventos = []
    for e in gen:
        eventos.append(e)
        if e["tipo"] == "permiso" and contestar:
            contestar(e)
    return eventos


def test_traduce_eventos_y_el_texto_final_manda():
    puente = aw.PuenteAsistente(fabrica=_AsistenteFalso)
    ev = _todos(puente.conversar("hazme un Word", "web-abc"))
    assert ev[0] == {"tipo": "modo", "modo": "asistente"}
    tipos = [e["tipo"] for e in ev]
    assert tipos == ["modo", "aviso", "plan", "texto", "texto", "aviso", "reemplazar"]
    assert ev[1]["texto"] == "Uso la habilidad documento-word" and ev[1]["titulo"] == aw.TITULO_AVISOS
    assert ev[2]["pasos"] == ["☐ 1. Investigar", "☐ 2. Escribir"]
    assert "".join(e["delta"] for e in ev if e["tipo"] == "texto") == "Hola mundo"
    assert "aprobó" in ev[5]["texto"]
    assert ev[-1] == {"tipo": "reemplazar", "texto": "Hola mundo.\n\n✓ Comprobado"}
    assert puente.asistente().conversacion == "web-abc"


def test_permiso_contestado_que_si_desde_la_pagina():
    falso = _AsistenteFalso(pedir_permiso=True)
    puente = aw.PuenteAsistente(fabrica=lambda: falso)
    vistos = []

    def contestar(e):
        vistos.append(e)
        assert e["accion"] == "escribir_archivo" and e["detalle"] == "ruta=nota.txt" and not e["confirmar_con_si"]
        assert puente.responder_permiso(e["id"], True) == {"ok": True}

    _todos(puente.conversar("guarda una nota"), contestar)
    assert len(vistos) == 1 and falso.permitido is True


def test_permiso_negado_y_pregunta_vencida():
    falso = _AsistenteFalso(pedir_permiso=True)
    puente = aw.PuenteAsistente(fabrica=lambda: falso)
    _todos(puente.conversar("guarda"), lambda e: puente.responder_permiso(e["id"], False))
    assert falso.permitido is False
    assert puente.responder_permiso("no-existe", True)["ok"] is False

    falso2 = _AsistenteFalso(pedir_permiso=True)
    corto = aw.PuenteAsistente(fabrica=lambda: falso2, segundos_permiso=0.05)
    _todos(corto.conversar("guarda"))          # nadie contesta: cuenta como NO
    assert falso2.permitido is False


def test_lo_irreversible_exige_escribir_si():
    falso = _AsistenteFalso(pedir_permiso=True, riesgo="IRREVERSIBLE")
    puente = aw.PuenteAsistente(fabrica=lambda: falso)
    respuestas = []

    def contestar(e):
        assert e["confirmar_con_si"]
        respuestas.append(puente.responder_permiso(e["id"], True, "si"))     # minúsculas no valen
        respuestas.append(puente.responder_permiso(e["id"], True, "SI"))

    _todos(puente.conversar("borra la carpeta"), contestar)
    assert respuestas[0]["ok"] is False and respuestas[1] == {"ok": True} and falso.permitido is True


def test_cerrar_la_pagina_cancela_y_niega_lo_pendiente():
    falso = _AsistenteFalso(pedir_permiso=True)
    puente = aw.PuenteAsistente(fabrica=lambda: falso)
    gen = puente.conversar("guarda")
    for e in gen:
        if e["tipo"] == "permiso":
            gen.close()                            # el navegador cortó la conexión
            break
    for _ in range(100):
        if falso.permitido is not None:
            break
        time.sleep(0.01)
    assert falso.permitido is False and falso.cancelado is True
    assert not puente._permisos


def test_si_el_asistente_no_arranca_mi_ia_sigue():
    def rota():
        raise ConnectionError("Ollama cerrado")

    puente = aw.PuenteAsistente(fabrica=rota)
    assert not puente.disponible() and "Ollama cerrado" in puente.estado()
    ev = list(puente.conversar("hola"))
    assert ev[0]["tipo"] == "error"


def test_un_error_dentro_del_asistente_se_muestra():
    puente = aw.PuenteAsistente(fabrica=lambda: _AsistenteFalso(falla=RuntimeError("se cayó")))
    ev = list(puente.conversar("hola"))
    assert ev[-1]["tipo"] == "error" and "se cayó" in ev[-1]["mensaje"]


def test_archivo_creado_se_registra_con_enlace(tmp_path, monkeypatch):
    monkeypatch.setattr(archivos.config, "ARCHIVOS", tmp_path / "almacen")
    pptx = tmp_path / "expo.pptx"
    pptx.write_bytes(b"PK\x03\x04 presentacion")
    ev = list(aw.traducir("archivo", {"ruta": str(pptx), "ok": True, "texto": "Creé expo.pptx"}))
    assert [e["tipo"] for e in ev] == ["aviso", "archivo"]
    assert ev[1]["nombre"] == "expo.pptx" and ev[1]["url"].startswith("/archivos/") and ev[1]["url"].endswith(".pptx")
    assert archivos.ruta_de(ev[1]["id"]).read_bytes() == pptx.read_bytes()
    malo = tmp_path / "virus.exe"
    malo.write_bytes(b"MZ")
    assert [e["tipo"] for e in aw.traducir("archivo", {"ruta": str(malo), "ok": True})] == ["aviso"]
    assert [e["tipo"] for e in aw.traducir("archivo", {"ruta": "no/existe.docx", "ok": False, "texto": "falló"})] == ["aviso"]


def test_nombre_de_conversacion_seguro():
    assert aw.nombre_conversacion("3f2a-..//\\x") == "web-3f2a-x"
    assert aw.nombre_conversacion(None) == "web"
    assert len(aw.nombre_conversacion("a" * 200)) <= 36


@pytest.mark.parametrize("frase,va_al_asistente", [
    ("hazme un informe en Word de la práctica de subredes", True),
    ("haz una hoja de Excel con mis gastos del mes", True),
    ("prepara una presentación de 6 diapositivas sobre reciclaje", True),
    ("crea un póster en PDF sobre los volcanes", False),       # diseño propio de Mi IA
    ("crea una presentación sobre el sistema solar en PDF", False),
    ("¿quién pintó la Mona Lisa?", False),
])
def test_office_va_al_asistente(frase, va_al_asistente):
    n = normalizar(frase)
    assert bool(PIDE_OFFICE.search(n) and not FORMATO_MI_IA.search(n)) is va_al_asistente


def test_mi_ia_elige_el_modelo_que_cabe_en_la_ram():
    from mi_ia.llm import elegir_modelo
    inst = ["qwen3.5:9b", "qwen3.5:4b", "qwen3.5:2b", "gemma3:4b"]
    assert elegir_modelo(inst, [], 12.0) == "qwen3.5:9b"
    assert elegir_modelo(inst, [], 5.5) == "qwen3.5:4b"            # el 9B pide 7.2 + 0.8 GB
    assert elegir_modelo(inst, ["qwen3.5:9b"], 1.0) == "qwen3.5:9b"  # ya cargado: no hay que meterlo otra vez
    assert elegir_modelo(inst, [], 1.0) == "qwen3.5:2b"             # nada cabe: el más chico
    assert elegir_modelo(inst, [], None) == "qwen3.5:9b"            # sin psutil no se puede medir
    assert elegir_modelo(["llama3:8b"], [], 12.0) == "llama3:8b"
    assert elegir_modelo([], [], 12.0) is None


def test_la_platica_corta_no_consulta_la_enciclopedia():
    from mi_ia.cerebro import es_platica
    for m in ["hola, ¿cómo estás?", "Buenos días", "gracias!", "¿quién eres?", "ok", "qué onda"]:
        assert es_platica(m), m
    for m in ["hola, ¿qué es una subred?", "¿Quién pintó la Mona Lisa?", "explícame la fotosíntesis",
              "hola, necesito que me expliques con detalle cómo funciona la memoria RAM de una computadora"]:
        assert not es_platica(m), m
