"""Proyectos largos por fases: diseño, pasos comprobados, pausa por cuota, reanudar e informe."""
import json
import subprocess
from pathlib import Path

import pytest

from modo_pro.metodo import proyecto_largo as PL
from modo_pro.metodo.proyecto_largo import EjecutorProyecto, PasoLargo, ProyectoLargo, comprobar, disenar, validar_diseno

DISENO = {
    "nombre": "Inventario de papelería", "objetivo": "Registrar productos y avisar cuando hay poco stock.",
    "entregables": ["programa en Python", "README"],
    "estructura": [{"archivo": "./inventario.py", "para_que": "lógica"}, {"archivo": "test_inventario.py", "para_que": "pruebas"},
                   {"archivo": "README.md", "para_que": "cómo usarlo"}],
    "decisiones": ["Python sin librerías externas"], "riesgos": ["datos inválidos"],
    "pasos": [
        {"titulo": "Lógica del inventario", "hacer": "clase Inventario", "archivos": ["inventario.py"],
         "comprobacion": "importa sin errores", "depende_de": []},
        {"titulo": "Pruebas", "hacer": "pruebas con pytest", "archivos": ["test_inventario.py"],
         "comprobacion": "pytest pasa", "depende_de": [1]},
        {"titulo": "README", "hacer": "cómo usarlo", "archivos": ["README.md"], "comprobacion": "existe", "depende_de": [1]},
        {"titulo": "Revisión final", "hacer": "revisar contra lo pedido", "archivos": [], "comprobacion": "todo cumple",
         "depende_de": [2, 3]},
    ],
}


class MotorJSON:
    def __init__(self, respuestas):
        self.respuestas, self.llamadas = list(respuestas), 0

    def chat(self, modelo, mensajes, formato=None, temperatura=0.2, num_ctx=8192):
        self.llamadas += 1
        return json.dumps(self.respuestas.pop(0))


def sin_pytest(*a, **k):
    return subprocess.CompletedProcess(a, 0, "", "")


def test_validar_diseno_revisa_pasos_y_dependencias():
    assert validar_diseno(DISENO) == []
    malo = dict(DISENO, pasos=DISENO["pasos"][:2])
    assert any("entre 4 y 14" in e for e in validar_diseno(malo))
    adelante = json.loads(json.dumps(DISENO))
    adelante["pasos"][0]["depende_de"] = [3]
    assert any("solo puede depender de pasos anteriores" in e for e in validar_diseno(adelante))


def test_disenar_reintenta_si_el_plan_no_sirve_y_limpia_rutas(tmp_path):
    malo = dict(DISENO, pasos=DISENO["pasos"][:2])
    motor = MotorJSON([malo, DISENO])
    p = disenar(motor, "m", "hazme un inventario", tmp_path / "inv")
    assert motor.llamadas == 2 and len(p.pasos) == 4 and p.estado == "en curso"
    assert p.estructura[0]["archivo"] == "inventario.py"                 # "./inventario.py" → relativo
    assert p.pasos[3].depende_de == [2, 3]


def _proyecto(tmp_path):
    p = disenar(MotorJSON([DISENO]), "m", "inventario", tmp_path / "inv", id_="abc123")
    return p


def test_construye_paso_a_paso_comprueba_y_cierra_con_informe(tmp_path):
    p = _proyecto(tmp_path)
    instrucciones, eventos = [], []
    contenido = {"inventario.py": "class Inventario:\n    pass\n", "test_inventario.py": "def test_x():\n    assert True\n",
                 "README.md": "# Inventario\n"}

    def correr(instr, conv):
        instrucciones.append((conv, instr))
        n = int(conv.split("-p")[1].split("-")[0])
        for archivo in p.pasos[n - 1].archivos:
            (Path(p.carpeta) / archivo).write_text(contenido[archivo], encoding="utf-8")
        return f"Hice el paso {n}."
    ej = EjecutorProyecto(tmp_path / "estado", correr, al_evento=lambda t, d: eventos.append(t), ejecutar=sin_pytest)
    informe = ej.construir(p)
    assert [c for c, _ in instrucciones] == [f"proyecto-abc123-p{i}" for i in (1, 2, 3, 4)]
    assert "Ya está hecho:\n1. Lógica del inventario" in instrucciones[1][1]      # cada paso sabe lo anterior
    assert "AHORA EL PASO 2 DE 4: Pruebas" in instrucciones[1][1]
    assert all(x.estado == "hecho" for x in p.pasos) and p.estado == "terminado"
    assert p.pasos[0].cambiados == ["inventario.py"]
    assert (Path(p.carpeta) / "PLAN_MIIA.md").read_text(encoding="utf-8").count("☑") == 4
    assert (Path(p.carpeta) / "INFORME_PROYECTO.md").exists() and "Estado:** terminado" in informe
    assert "plan" in eventos and "paso" in eventos
    guardado = ProyectoLargo.cargar(tmp_path / "estado" / "abc123.json")
    assert guardado.estado == "terminado" and guardado.pasos[1].resumen == "Hice el paso 2."


def test_paso_que_no_pasa_la_comprobacion_se_corrige_y_si_no_falla(tmp_path):
    p = _proyecto(tmp_path)
    llamadas = []

    def correr(instr, conv):
        llamadas.append(conv)
        if conv.startswith("proyecto-abc123-p1"):
            (Path(p.carpeta)).mkdir(parents=True, exist_ok=True)
            # primero con error de sintaxis; en la corrección queda bien
            codigo = "def mal(:\n" if conv == "proyecto-abc123-p1" else "class Inventario:\n    pass\n"
            (Path(p.carpeta) / "inventario.py").write_text(codigo, encoding="utf-8")
        return "listo"
    ej = EjecutorProyecto(tmp_path / "estado", correr, ejecutar=sin_pytest)
    ej.construir(p)
    assert llamadas[:2] == ["proyecto-abc123-p1", "proyecto-abc123-p1-c1"]      # corrigió con el error real
    assert p.pasos[0].estado == "hecho"
    assert p.pasos[1].estado == "fallo" and "No existe test_inventario.py" in p.pasos[1].errores
    assert p.pasos[3].estado == "omitido"                                       # depende del paso que falló
    assert p.estado == "con fallos"
    assert sum(c.startswith("proyecto-abc123-p2") for c in llamadas) == 1 + PL.MAX_CORRECCIONES


def test_pausa_si_quedan_pocas_consultas_y_continua_despues(tmp_path):
    p = _proyecto(tmp_path)
    quedan = [20]

    def correr(instr, conv):
        n = int(conv.split("-p")[1].split("-")[0])
        Path(p.carpeta).mkdir(parents=True, exist_ok=True)
        for archivo in p.pasos[n - 1].archivos:
            (Path(p.carpeta) / archivo).write_text("x = 1\n" if archivo.endswith(".py") else "# ok\n", encoding="utf-8")
        quedan[0] -= 10
        return "ok"
    ej = EjecutorProyecto(tmp_path / "estado", correr, restantes=lambda: quedan[0], ejecutar=sin_pytest)
    texto = ej.construir(p)
    assert p.estado == "pausado" and p.hechos() == 2 and "/proyecto continuar abc123" in texto
    retomado = ej.buscar()                                    # el último en pausa
    assert retomado.id == "abc123" and retomado.hechos() == 2
    quedan[0] = 50
    ej.construir(retomado)
    assert retomado.estado == "terminado" and retomado.hechos() == 4


def test_un_error_de_la_nube_pausa_sin_perder_lo_hecho(tmp_path):
    p = _proyecto(tmp_path)

    def correr(instr, conv):
        raise RuntimeError("Se acabaron por hoy las consultas gratis")
    texto = EjecutorProyecto(tmp_path / "estado", correr, ejecutar=sin_pytest).construir(p)
    assert p.estado == "pausado" and p.pasos[0].estado == "pendiente" and "consultas gratis" in texto


def test_comprobar_detecta_vacios_sintaxis_json_incompletos_y_pruebas(tmp_path):
    (tmp_path / "a.py").write_text("def f(:\n", encoding="utf-8")
    (tmp_path / "b.json").write_text("{malo", encoding="utf-8")
    (tmp_path / "c.md").write_text("", encoding="utf-8")
    (tmp_path / "d.py").write_text("x = 1\n# ... resto igual\n", encoding="utf-8")
    (tmp_path / "test_x.py").write_text("def test_x():\n    assert False\n", encoding="utf-8")
    vistas = []

    def falla(cmd, **kw):
        vistas.append((cmd, kw.get("cwd")))
        return subprocess.CompletedProcess(cmd, 1, "1 failed: test_x", "")
    ok, problemas = comprobar(tmp_path, ["a.py", "b.json", "c.md", "d.py", "falta.txt"], ejecutar=falla)
    texto = "\n".join(problemas)
    assert not ok
    for esperado in ("a.py tiene un error de sintaxis", "b.json no es JSON válido", "c.md está vacío", "d.py quedó incompleto",
                     "No existe falta.txt", "Las pruebas del proyecto fallan"):
        assert esperado in texto
    assert vistas and "pytest" in vistas[0][0] and vistas[0][1] == str(tmp_path)


def test_comprobar_con_pruebas_reales_que_pasan(tmp_path):
    (tmp_path / "suma.py").write_text("def suma(a, b):\n    return a + b\n", encoding="utf-8")
    (tmp_path / "test_suma.py").write_text("from suma import suma\n\ndef test_suma():\n    assert suma(2, 3) == 5\n", encoding="utf-8")
    assert comprobar(tmp_path, ["suma.py", "test_suma.py"]) == (True, [])


def test_nombre_de_carpeta_y_rutas():
    assert PL.nombre_carpeta("Hazme un sistema de inventario para la papelería") == "sistema_inventario_papeleria"
    assert PL._ruta_limpia("./src/a.py") == "src/a.py" and PL._ruta_limpia(".gitignore") == ".gitignore"
    assert PL._ruta_limpia("C:/x/proy/src/a.py", "C:/x/proy") == "src/a.py"


# ---------------------------------------------------------------------------- de punta a punta con el asistente
def test_asistente_hace_un_proyecto_largo_de_punta_a_punta(tmp_path, monkeypatch):
    from github_falso import GitHubFalso
    from modo_pro.asistente import Asistente
    from modo_pro.nube.motor import crear_motor_nube
    from modo_pro.nucleo.config import Config
    gh = GitHubFalso()
    monkeypatch.setenv("MI_IA_GITHUB_TOKEN", "t")
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()
    config = Config(datos=str(tmp_path / "datos"), nombre_usuario="Ana", carpetas_permitidas=[str(trabajo)], motor="github",
                    revisar_entregas=False)
    a = Asistente(config, motor=crear_motor_nube(config, abrir=gh), carpeta=trabajo, leer_ram=lambda: 8.0)
    diseno = json.loads(json.dumps(DISENO))
    diseno["estructura"] = [{"archivo": "inventario.py", "para_que": "lógica"}]
    for p in diseno["pasos"][1:]:
        p["archivos"] = []
    gh.responder(json.dumps(diseno))                                                   # el diseño
    gh.responder(herramientas=[{"nombre": "escribir_archivo",                          # paso 1: escribe el código
                                "argumentos": {"ruta": "inventario.py", "contenido": "class Inventario:\n    pass\n"}}])
    gh.responder("Escribí inventario.py con la clase Inventario.")
    for n in (2, 3, 4):
        gh.responder(f"Paso {n} listo.")
    eventos = []
    final = a.responder("/proyecto largo hazme un sistema de inventario para una papelería",
                        al_evento=lambda t, d: eventos.append(t), permitir=lambda s: True)
    carpeta = trabajo / "sistema_inventario_papeleria"
    assert (carpeta / "inventario.py").read_text(encoding="utf-8").startswith("class Inventario")
    assert (carpeta / "PLAN_MIIA.md").exists() and (carpeta / "INFORME_PROYECTO.md").exists()
    assert "Estado:** terminado" in final
    assert "plan" in eventos and "paso" in eventos
    assert a.carpeta == trabajo and not getattr(a, "_paso_proyecto", False)          # todo vuelve a como estaba
    lista = a.responder("/proyecto lista")
    assert "terminado · 4/4 pasos" in lista and "Inventario de papelería" in lista
    assert "No hay un proyecto en pausa" in a.responder("/proyecto continuar")
    ident = lista.split("]")[0].strip("[")
    assert "ya está terminado" in a.responder(f"/proyecto continuar {ident}")


def test_pedido_largo_ofrece_hacerlo_por_fases(tmp_path, monkeypatch):
    from github_falso import GitHubFalso
    from modo_pro.asistente import Asistente
    from modo_pro.nube.motor import crear_motor_nube
    from modo_pro.nucleo.config import Config
    gh = GitHubFalso()
    monkeypatch.setenv("MI_IA_GITHUB_TOKEN", "t")
    trabajo = tmp_path / "trabajo"
    trabajo.mkdir()
    config = Config(datos=str(tmp_path / "datos"), carpetas_permitidas=[str(trabajo)], motor="github", revisar_entregas=False)
    a = Asistente(config, motor=crear_motor_nube(config, abrir=gh), carpeta=trabajo, leer_ram=lambda: 8.0)
    llamado = []
    monkeypatch.setattr(a, "_proyecto_largo", lambda pedido, ev, carpeta=None: llamado.append(pedido) or "hecho por fases")
    preguntas = []
    pedido = "programa un sistema completo de inventario con base de datos, login y reportes en excel"
    r = a.responder(pedido, permitir=lambda s: preguntas.append(s["texto"]) or True)
    assert r == "hecho por fases" and llamado == [pedido]
    assert "proyecto largo" in preguntas[0]


def test_solo_lo_grande_se_hace_por_fases():
    from modo_pro.metodo.proyecto_largo import merece_proyecto_largo, ruta_pedida
    assert not merece_proyecto_largo("hazme un programa en python que pida calificaciones, calcule el promedio y "
                                     "diga si aprobó. Guárdalo en C:\\Users\\yo\\prueba\\promedio.py y pruébalo")
    assert not merece_proyecto_largo("hazme un programa que sume dos números")
    assert merece_proyecto_largo("programa un sistema completo de inventario con base de datos, login y reportes")
    assert merece_proyecto_largo("haz una tienda en línea con carrito")
    assert str(ruta_pedida("guárdalo en C:\\Users\\yo\\prueba\\promedio.py y pruébalo")).endswith("prueba")
    assert ruta_pedida("hazme un juego") is None
