from mi_ia import skills


def test_indice_carga_skills():
    nombres = {s["nombre"] for s in skills.indice()}
    assert {"visualizacion", "documentos-web", "depuracion", "omnia-sobre-si-misma"} <= nombres


def test_elige_por_disparador_sin_acentos():
    assert [s["nombre"] for s in skills.elegir("hazme una grafica de ventas")][0] == "visualizacion"


def test_no_activa_por_fragmento_de_palabra():
    # "error" no debe activarse dentro de "terrorífico"
    assert "depuracion" not in [s["nombre"] for s in skills.elegir("una película terrorífica")]


def test_texto_para_quita_encabezado_y_limita():
    texto, usadas = skills.texto_para("tengo un error en mi código, revisa mi código y hazme una gráfica")
    assert texto.startswith("SKILLS ACTIVAS")
    assert "---" not in texto.split("\n", 2)[2][:10]
    assert 1 <= len(usadas) <= skills.MAX_SKILLS


def test_sin_skills_devuelve_vacio():
    assert skills.texto_para("hola") == ("", [])
