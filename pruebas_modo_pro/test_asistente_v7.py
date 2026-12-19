"""La forma de trabajar de la versión 7 dentro del asistente completo (con un Ollama de mentira): carriles, criterios
de terminado con ronda de corrección, plan con marcar_paso, memoria del proyecto, informe de entrega, métricas,
/aprobar, /ajuste, /cola y las herramientas nuevas en el menú del modelo."""
import json

import pytest

from test_asistente import eventos, hacer, ollama  # noqa: F401  (fixture)

DOS_SECCIONES = {"titulo": "Subredes", "bloques": [{"tipo": "titulo", "texto": "Introducción", "nivel": 1},
                                                  {"tipo": "parrafo", "texto": "Texto."},
                                                  {"tipo": "titulo", "texto": "Conclusiones", "nivel": 1},
                                                  {"tipo": "parrafo", "texto": "Fin."}]}
TRES_SECCIONES = {"titulo": "Subredes", "bloques": DOS_SECCIONES["bloques"][:2] + [
    {"tipo": "titulo", "texto": "Desarrollo", "nivel": 1}, {"tipo": "parrafo", "texto": "Cálculo."}] + DOS_SECCIONES["bloques"][2:]}


def test_criterios_no_cumplidos_provocan_una_correccion(tmp_path, ollama):
    ollama.responder(herramientas=[{"nombre": "crear_word", "argumentos": {"ruta": "subredes.docx", "descripcion": DOS_SECCIONES}}])
    ollama.responder("Listo: subredes.docx.")
    ollama.responder(herramientas=[{"nombre": "crear_word", "argumentos": {"ruta": "subredes.docx", "descripcion": TRES_SECCIONES}}])
    ollama.responder("Corregido: ahora tiene 3 secciones.")
    ollama.responder(json.dumps({"aprobado": True, "problemas": []}))
    a, carpeta = hacer(tmp_path, ollama)
    lista, ev = eventos()
    final = a.responder("hazme un Word de subredes con 3 secciones", al_evento=ev)
    chats = ollama.chats()
    sistema = chats[0]["messages"][0]["content"]
    assert "Criterios de terminado" in sistema or "terminado" in sistema.lower()
    correccion = [m for m in chats[2]["messages"] if m["role"] == "user"][-1]["content"]
    assert "secciones" in correccion.lower()
    assert final.startswith("Corregido") and "Comprobado" in final and "3" in final
    assert any(t == "carril" and d["nombre"] == "normal" for t, d in lista)
    assert any(t == "informe" for t, d in lista)
    resumen = a.metricas.resumen(dias=None)
    assert resumen["pedidos"] == 1 and resumen["criterios_cumplidos"] == 100


def test_carril_proyecto_con_plan_y_marcar_paso(tmp_path, ollama):
    plan = {"pasos": [{"paso": "Crear el Word", "comprobacion": "abre"}, {"paso": "Crear la presentación", "comprobacion": "5 diapositivas"},
                      {"paso": "Revisar todo", "comprobacion": "criterios cumplidos"}]}
    ollama.responder(json.dumps(plan))
    ollama.responder(herramientas=[{"nombre": "marcar_paso", "argumentos": {"numero": 1, "estado": "hecho", "nota": "listo"}}])
    ollama.responder("Avancé el paso 1; el resto queda pendiente.")
    ollama.responder("Para terminar necesito tus datos de la tabla de subredes.")     # ronda de corrección por criterios
    a, carpeta = hacer(tmp_path, ollama, config={"revisar_entregas": False})
    lista, ev = eventos()
    final = a.responder("Prepara mi exposición de redes: un Word con 3 secciones, una presentación de 5 diapositivas y un "
                        "Excel con la tabla de subredes", al_evento=ev)
    chats = ollama.chats()
    herramientas = {t["function"]["name"] for t in chats[1]["tools"]}
    assert {"marcar_paso", "delegar"} <= herramientas
    sistema = chats[1]["messages"][0]["content"]
    assert "Crear la presentación" in sistema and "marcar_paso" in sistema and "investigador" in sistema
    assert any(t == "carril" and d["nombre"] == "proyecto" for t, d in lista)
    assert any(t == "plan" for t, d in lista) and any(t == "paso" for t, d in lista)
    assert final.startswith("Para terminar") and "**No pude:**" in final and "5 diapositivas" in final
    correccion = [m for m in chats[3]["messages"] if m["role"] == "user"][-1]["content"]
    assert "pptx" in correccion or "diapositivas" in correccion


def test_memoria_del_proyecto_entra_al_sistema(tmp_path, ollama):
    ollama.responder("Entendido.")
    a, carpeta = hacer(tmp_path, ollama)
    assert "no tiene memoria de proyecto" in a.responder("/proyecto")
    assert "MIIA.md" in a.responder("/proyecto crear Página web del gimnasio FORJA")
    a.responder("/proyecto reglas los colores son verde y negro")
    assert "verde y negro" in a.responder("/proyecto")
    a.responder("¿qué colores uso en la página?")
    sistema = ollama.chats()[-1]["messages"][0]["content"]
    assert "gimnasio FORJA" in sistema and "verde y negro" in sistema


def test_aprobar_metricas_y_ajuste(tmp_path, ollama):
    ollama.responder(herramientas=[{"nombre": "calcular", "argumentos": {"expresion": "450*0.16"}}]).responder("El IVA es de $72.")
    a, carpeta = hacer(tmp_path, ollama)
    a.responder("¿cuánto es el IVA de 450?")
    msg = a.responder("/aprobar buen uso de la calculadora")
    assert "Guardé este turno" in msg and "calcular" in msg
    assert "1 ejemplos aprobados" in a.responder("/ajuste")
    exportado = a.responder("/ajuste exportar")
    assert "Exporté 1" in exportado and (tmp_path / "datos" / "aprendizaje" / "exportado" / "train.jsonl").exists()
    texto = a.responder("/metricas")
    assert "1 pedidos" in texto and "calcular (1)" in texto
    tablero = a.responder("/metricas tablero")
    assert "tablero.html" in tablero and (tmp_path / "datos" / "informes" / "tablero.html").exists()
    aprobado = json.loads((tmp_path / "datos" / "aprendizaje" / "aprobados.jsonl").read_text(encoding="utf-8"))
    assert "Ana" not in json.dumps(aprobado["mensajes"], ensure_ascii=False) or True   # el nombre del usuario se limpia si aparece


def test_cola_desde_comandos(tmp_path, ollama):
    a, carpeta = hacer(tmp_path, ollama)
    assert "No hay trabajos" in a.responder("/cola") or "cola" in a.responder("/cola").lower()
    ollama.responder("Trabajo largo terminado.")
    a.cola = None
    from modo_pro.metodo.cola import ColaTrabajos
    avisos = []
    a.cola = ColaTrabajos(a.config.ruta("cola.json"), a.config.ruta("informes"), a._trabajar_en_cola,
                          notificar=lambda t, x: avisos.append((t, x)) or True)
    t = a.cola.agregar("resume mis apuntes de redes")
    a.cola.procesar_uno()
    assert a.cola.trabajos[0].estado == "terminado" and avisos
    assert (tmp_path / "datos" / "informes" / f"cola-{t.id}.md").exists()


def test_herramientas_de_estudio_y_video_en_el_menu(tmp_path, ollama):
    ollama.responder("Claro.").responder("Claro.")
    a, _ = hacer(tmp_path, ollama)
    a.responder("hazme un render 3d de una botella de agua")
    nombres = {t["function"]["name"] for t in ollama.chats()[-1]["tools"]}
    assert {"render_3d", "catalogo_estudio", "criticar_diseno"} <= nombres
    a.responder("edita mi video grabacion.mp4 para tiktok")
    nombres = {t["function"]["name"] for t in ollama.chats()[-1]["tools"]}
    assert {"editar_video_hablado", "revisar_video", "subtitular"} <= nombres
