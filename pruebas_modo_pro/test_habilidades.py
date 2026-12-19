

def test_un_programa_de_python_no_elige_la_habilidad_de_excel():
    from modo_pro.habilidades.cargador import Biblioteca, CARPETAS_INCLUIDAS
    b = Biblioteca(CARPETAS_INCLUIDAS)
    elegidas = [h.nombre for h, _ in b.elegir("hazme un programa en python que pida calificaciones y calcule el promedio")]
    assert "hoja-excel" not in elegidas and "xlsx" not in elegidas
    assert "hoja-excel" in [h.nombre for h, _ in b.elegir("hazme una hoja de excel con mis calificaciones")]
