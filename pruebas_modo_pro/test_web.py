import time

from modo_pro.nucleo.config import Config
from modo_pro.nucleo.llm import ClienteFalso
from modo_pro.web import PuenteWeb


def _proyecto(tmp_path):
    p = tmp_path / "p"
    p.mkdir()
    (p / "saludo.py").write_text('def saludo():\n    return "hola"\n', encoding="utf-8")
    return p


def _cliente(con_riesgo=False):
    plan = {"objetivo": "Cambiar el saludo", "pasos": [{"id": 1, "descripcion": "Cambiar el saludo", "tipo": "editar", "archivos": ["saludo.py"],
                                        "verificacion": 'contiene: saludo.py | return "Hola"', "riesgo": "alto" if con_riesgo else "bajo"}]}
    return ClienteFalso([plan, {"accion": "reemplazar", "ruta": "saludo.py", "viejo": 'return "hola"', "nuevo": 'return "Hola"', "motivo": "x"},
                         {"accion": "terminar", "resumen": "ok", "motivo": "x"}, {"cumple": True, "motivos": ["ok"]}])


def test_tarea_en_segundo_plano_con_avance(tmp_path):
    puente = PuenteWeb(Config(datos=str(tmp_path / "d")), _cliente())
    id_t = puente.iniciar("pon el saludo con mayúscula", _proyecto(tmp_path))["id_tarea"]
    assert puente.esperar(id_t, 60)
    e = puente.estado(id_t)
    assert e["terminado"] and not e["error"] and "Terminado" in e["informe"]
    assert any("Fase 1" in n for n in e["notas"]) and puente.estado(id_t, desde=e["total_notas"])["notas"] == []


def test_pregunta_pendiente_y_respuesta(tmp_path):
    puente = PuenteWeb(Config(datos=str(tmp_path / "d")), _cliente(con_riesgo=True), segundos_para_responder=30)
    id_t = puente.iniciar("pon el saludo con mayúscula", _proyecto(tmp_path))["id_tarea"]
    for _ in range(200):
        preguntas = puente.estado(id_t)["preguntas"]
        if preguntas:
            break
        time.sleep(0.05)
    assert preguntas and preguntas[0]["riesgo"] == "EXTERNO"
    assert not puente.responder(id_t, "inexistente", True)["ok"]
    assert puente.responder(id_t, preguntas[0]["id"], True)["ok"]
    assert puente.esperar(id_t, 60) and "Terminado" in puente.estado(id_t)["informe"]


def test_sin_respuesta_cuenta_como_no(tmp_path):
    puente = PuenteWeb(Config(datos=str(tmp_path / "d")), _cliente(con_riesgo=True), segundos_para_responder=0.2)
    id_t = puente.iniciar("pon el saludo con mayúscula", _proyecto(tmp_path))["id_tarea"]
    assert puente.esperar(id_t, 60)
    e = puente.estado(id_t)
    assert any("Nadie respondió" in n for n in e["notas"]) and "riesgo alto" in e["informe"]


def test_estado_de_tarea_inexistente(tmp_path):
    assert "error" in PuenteWeb(Config(datos=str(tmp_path))).estado("nada")
