from modo_pro.integracion import AYUDA, atender, es_tarea_larga
from modo_pro.nucleo.config import Config
from modo_pro.nucleo.llm import ClienteFalso
from modo_pro.nucleo.permisos import siempre_no, siempre_si


def test_conversacion_normal_no_se_toca(tmp_path):
    c = Config(datos=str(tmp_path))
    assert atender("hola, ¿cómo estás?", tmp_path, c, preguntar=siempre_si) is None
    assert atender("crea un proyecto de página web para el gimnasio", tmp_path, c, preguntar=siempre_no) is None


def test_comandos_basicos(tmp_path):
    c = Config(datos=str(tmp_path))
    assert atender("/ayuda", tmp_path, c) == AYUDA
    assert atender("/tareas", tmp_path, c) == "No hay tareas guardadas."
    assert "RAM" in atender("/diagnostico", tmp_path, c)
    assert atender("/lecciones", tmp_path, c).startswith("Todavía")
    assert atender("/desconocido", tmp_path, c) is None
    assert "Dime la tarea" in atender("/pro", tmp_path, c)


def test_es_tarea_larga():
    assert es_tarea_larga("Hazme una página web para mi gimnasio con horarios")
    assert es_tarea_larga("1. lee el archivo\n2. arregla el error\n3. corre las pruebas")
    assert not es_tarea_larga("¿Qué es TCP?")


def test_pro_de_punta_a_punta(tmp_path):
    proyecto = tmp_path / "p"
    proyecto.mkdir()
    (proyecto / "saludo.py").write_text('def saludo():\n    return "hola"\n', encoding="utf-8")
    plan = {"objetivo": "mayúsculas", "pasos": [{"id": 1, "descripcion": "Cambiar el saludo", "tipo": "editar", "archivos": ["saludo.py"],
                                                 "verificacion": "contiene: saludo.py | return \"Hola\""}]}
    cliente = ClienteFalso([plan, {"accion": "reemplazar", "ruta": "saludo.py", "viejo": 'return "hola"', "nuevo": 'return "Hola"', "motivo": "x"},
                            {"accion": "terminar", "resumen": "ok", "motivo": "x"}, {"cumple": True, "motivos": ["cumple"]}])
    texto = atender("/pro pon el saludo con mayúscula", proyecto, Config(datos=str(tmp_path / "d")), cliente, siempre_si, mostrar=lambda _: None)
    assert "Terminado" in texto and "id de la tarea" in texto and 'return "Hola"' in (proyecto / "saludo.py").read_text()
