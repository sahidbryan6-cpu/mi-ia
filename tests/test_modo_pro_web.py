"""Integración de Mi IA con el modo profesional: ruteo de comandos y candados de seguridad."""
import time

import pytest

from mi_ia import modo_pro_web as mpw
from modo_pro.nucleo.config import Config


@pytest.fixture
def config(tmp_path):
    (tmp_path / "proyectos" / "uno").mkdir(parents=True)
    return Config(datos=str(tmp_path / "datos"), carpetas_permitidas=[str(tmp_path / "proyectos")])


def test_comandos_con_permisos_van_al_puente():
    assert mpw.atender_rapido("/pro arregla la suma") == {"tipo": "modo_pro", "comando": "/pro arregla la suma"}
    assert mpw.atender_rapido("/instalar ffmpeg")["tipo"] == "modo_pro"


def test_conversacion_normal_no_se_toca():
    assert mpw.atender_rapido("hola, ¿cómo estás?") is None
    assert mpw.atender_rapido("/comando-que-no-existe") is None


def test_ayuda_responde_directo(config):
    ev = mpw.atender_rapido("/ayuda", config)
    assert ev["tipo"] == "texto" and "/pro <tarea>" in ev["delta"]


def test_tareas_sin_historial(config):
    assert mpw.atender_rapido("/tareas", config)["delta"] == "No hay tareas guardadas."


def test_carpeta_fuera_de_las_permitidas_se_rechaza(config, tmp_path):
    assert mpw.carpeta_proyecto(None, config) == (tmp_path / "proyectos").resolve()
    assert mpw.carpeta_proyecto(str(tmp_path / "proyectos" / "uno"), config).name == "uno"
    with pytest.raises(ValueError):
        mpw.carpeta_proyecto(str(tmp_path / "otra"), config)
    with pytest.raises(ValueError):
        mpw.validar_comando(f'/pro en "{tmp_path / "otra"}" borra todo', config)
    mpw.validar_comando(f"/pro en {tmp_path / 'proyectos' / 'uno'} arregla", config)


def test_otras_paginas_no_pueden_usar_el_puente():
    assert mpw.origen_permitido("http://localhost:8765", "localhost:8765", 8765)
    assert mpw.origen_permitido(None, "127.0.0.1:8765", 8765)
    assert not mpw.origen_permitido("https://pagina-maliciosa.example", "localhost:8765", 8765)
    assert not mpw.origen_permitido(None, "atacante.example:8765", 8765)  # DNS rebinding
    assert not mpw.origen_permitido("null", "localhost:8765", 8765)


def test_puente_corre_un_comando_y_termina(config, tmp_path):
    puente = mpw.PuenteMiIA(config)
    tarea = puente.iniciar_comando("/tareas", tmp_path / "proyectos")
    assert puente.esperar(tarea["id_tarea"], 10)
    estado = puente.estado(tarea["id_tarea"])
    assert estado["terminado"] and estado["informe"] == "No hay tareas guardadas."


def test_pregunta_sin_respuesta_cuenta_como_no(config):
    from modo_pro.nucleo.permisos import Riesgo, Solicitud
    puente = mpw.PuenteMiIA(config, segundos_para_responder=0.2)
    t = mpw._Tarea("x", "prueba")
    inicio = time.time()
    assert puente._preguntar(t)(Solicitud("instalar", "ffmpeg", Riesgo.EXTERNO)) is False
    assert time.time() - inicio < 2 and "NO" in t.notas[-1]
