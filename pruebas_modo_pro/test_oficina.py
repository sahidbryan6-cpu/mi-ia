"""Archivos terminados de Office: se construyen desde JSON, se vuelven a abrir y se revisan."""
import shutil

import pytest
from PIL import Image

from modo_pro.oficina.excel import ErrorHoja, a_ingles, crear_excel
from modo_pro.oficina.powerpoint import ErrorPresentacion, contraste, crear_presentacion, normalizar
from modo_pro.oficina.verificar import revisar, texto_docx, valores_calculados
from modo_pro.oficina.word import ErrorDocumento, crear_word

from modo_pro.oficina.verificar import soffice as _soffice
hay_libreoffice = pytest.mark.skipif(not _soffice(), reason="LibreOffice no instalado")


@pytest.fixture
def imagen(tmp_path):
    ruta = tmp_path / "grafica.png"
    Image.new("RGB", (400, 240), "#DBEAFE").save(ruta)
    return ruta


def _documento():
    return {"titulo": "Práctica 3", "autor": "Ana", "portada": True, "indice": True, "encabezado": "Redes", "bloques": [
        {"tipo": "titulo", "texto": "Introducción", "nivel": 1},
        {"tipo": "parrafo", "texto": "Se divide la red en subredes."},
        {"tipo": "lista", "elementos": ["uno", "dos"], "numerada": True},
        {"tipo": "tabla", "titulo": "Tabla 1", "encabezados": ["Red", "Máscara"], "filas": [["10.0.0.0", "/26"]]},
        {"tipo": "imagen", "ruta": "grafica.png", "pie": "Figura 1"},
        {"tipo": "codigo", "texto": "ping 10.0.0.1"},
        {"tipo": "referencias", "elementos": ["Tanenbaum, A. (2011). Redes. Pearson."]}]}


def test_word_completo_y_revisado(tmp_path, imagen):
    ruta = crear_word(_documento(), tmp_path / "practica.docx")
    r = revisar(ruta, {"texto": ["Introducción", "Referencias"], "tablas": 1, "imágenes": 1}, visual=False)
    assert r.ok, r.problemas
    assert r.conteo["títulos"] >= 3 and "ping 10.0.0.1" in texto_docx(ruta)


def test_word_rechaza_descripciones_malas_con_motivo_claro(tmp_path):
    with pytest.raises(ErrorDocumento) as e:
        crear_word({"bloques": [{"tipo": "tabla", "encabezados": ["a", "b"], "filas": [["1"]]}, {"tipo": "foto"},
                                {"tipo": "imagen", "ruta": "no_existe.png"}]}, tmp_path / "x.docx")
    msg = str(e.value)
    assert "fila 1 tiene 1 celdas" in msg and "'foto' no existe" in msg and "no existe no_existe.png" in msg
    assert not (tmp_path / "x.docx").exists()


def test_revisar_detecta_lo_que_falta(tmp_path, imagen):
    ruta = crear_word(_documento(), tmp_path / "p.docx")
    r = revisar(ruta, {"texto": ["Conclusiones"], "tablas": 3}, visual=False)
    assert not r.ok and any("Conclusiones" in p for p in r.problemas) and any("tablas" in p for p in r.problemas)
    assert not revisar(tmp_path / "no.docx").ok


def test_excel_numeros_formulas_totales_y_grafica(tmp_path):
    ruta = crear_excel({"hojas": [{"nombre": "Ventas", "encabezados": ["Mes", "Importe", "IVA"],
                                   "filas": [["Enero", "449.50", "=B2*0.16"], ["Febrero", 539.4, "=B3*0.16"]],
                                   "formatos": {"B": "moneda"}, "totales": {"columnas": ["B"]},
                                   "grafica": {"tipo": "barras", "titulo": "Ventas", "categorias": "A2:A3", "valores": "B1:B3"}}]},
                       tmp_path / "v.xlsx")
    from openpyxl import load_workbook
    ws = load_workbook(ruta)["Ventas"]
    assert ws["B2"].value == 449.5 and ws["B4"].value == "=SUM(B2:B3)" and ws["A4"].value == "Total"
    assert ws.freeze_panes == "A2" and len(ws._charts) == 1
    assert revisar(ruta, {"hojas": ["Ventas"]}, visual=False).conteo["fórmulas"] == 3


def test_formulas_en_espanol_se_convierten():
    assert a_ingles("=SUMA(B2:B5;C2)") == "=SUM(B2:B5,C2)"
    assert a_ingles('=SI(A1>5;"alto";"bajo")') == '=IF(A1>5,"alto","bajo")'
    assert a_ingles("=PROMEDIO(A1:A3)") == "=AVERAGE(A1:A3)"


def test_excel_rechaza_nombres_y_celdas_invalidas(tmp_path):
    with pytest.raises(ErrorHoja, match="no es válido"):
        crear_excel({"hojas": [{"nombre": "Ventas/2026", "encabezados": ["a"]}]}, tmp_path / "x.xlsx")
    with pytest.raises(ErrorHoja, match="no es una celda"):
        crear_excel({"hojas": [{"nombre": "A", "formulas": {"B0": "=1"}}]}, tmp_path / "x.xlsx")


@hay_libreoffice
def test_excel_recalculado_detecta_errores_y_da_valores(tmp_path):
    ruta = crear_excel({"hojas": [{"nombre": "Datos", "encabezados": ["A", "B"], "filas": [[10, 0], [20, 5]],
                                   "totales": {"columnas": ["A"]}, "formulas": {"C2": "=A2/B2", "C3": "=A3/B3"}}]}, tmp_path / "d.xlsx")
    valores = valores_calculados(ruta, tmp_path / "recalc")
    assert valores["Datos!A4"] == 30 and valores["Datos!C3"] == 4 and valores["Datos!C2"] == "#DIV/0!"
    r = revisar(ruta, carpeta_previas=tmp_path / "prev")
    assert not r.ok and any("#DIV/0!" in p for p in r.problemas) and r.pdf.endswith(".pdf")


def test_powerpoint_parte_vinetas_y_revisa(tmp_path, imagen):
    desc = {"titulo": "Expo", "diapositivas": [
        {"tipo": "titulo", "titulo": "Expo", "subtitulo": "Equipo 3"},
        {"tipo": "viñetas", "titulo": "Puntos", "viñetas": [f"punto {i}" for i in range(9)], "notas": "decir esto"},
        {"tipo": "imagen", "titulo": "Gráfica", "ruta": str(imagen)},
        {"tipo": "tabla", "titulo": "Tabla", "encabezados": ["a", "b"], "filas": [["1", "2"]]},
        {"tipo": "cierre", "titulo": "Gracias"}]}
    assert len(normalizar(desc)["diapositivas"]) == 6
    ruta = crear_presentacion(desc, tmp_path / "e.pptx")
    r = revisar(ruta, {"diapositivas": 6, "texto": ["punto 8"]}, visual=False)
    assert r.ok, r.problemas
    assert r.conteo["con notas"] == 2 and r.conteo["imágenes"] == 1


def test_powerpoint_rechaza_poco_contraste():
    assert contraste("#FFFFFF", "#000000") == 21.0
    with pytest.raises(ErrorPresentacion, match="contraste"):
        crear_presentacion({"tema": {"fondo": "#FFFFFF", "texto": "#FFFF66"}, "diapositivas": [{"tipo": "titulo", "titulo": "x"}]}, "x.pptx")


@hay_libreoffice
def test_vista_previa_con_libreoffice(tmp_path, imagen):
    ruta = crear_word(_documento(), tmp_path / "p.docx")
    r = revisar(ruta, carpeta_previas=tmp_path / "prev")
    assert r.ok and r.pdf and r.imagen.endswith(".png")


def test_libreoffice_fuera_del_path_como_en_windows(tmp_path, monkeypatch):
    from modo_pro.oficina import verificar
    falso = tmp_path / "LibreOffice" / "program" / "soffice.exe"
    falso.parent.mkdir(parents=True)
    falso.write_text("")
    monkeypatch.setattr(verificar.shutil, "which", lambda nombre: None)
    assert verificar.soffice([str(falso)]) == str(falso)
    assert verificar.soffice([str(tmp_path / "no-existe.exe")]) == ""



def test_verificador_detecta_total_escrito_a_mano_y_formula_repetida(tmp_path):
    # Caso real: el 4B dejó «Total 1850» escrito a mano (la suma era 2185) y repitió =SUM(B2:B7) en C2, y dijo «sin errores».
    from openpyxl import Workbook
    from modo_pro.oficina.verificar import problemas_de_calculo, revisar
    lb = Workbook()
    ws = lb.active
    ws.title = "Gastos"
    for i, (k, v) in enumerate([("Concepto", "Monto"), ("Renta", 1200), ("Comida", 450), ("Ocio", 535)], 1):
        ws.cell(i, 1, k), ws.cell(i, 2, v)
    ws["C2"] = "=SUM(B2:B4)"
    ws["A5"], ws["B5"] = "Total", "=SUM(B2:B4)"
    r = lb.create_sheet("Resumen")
    r["A2"], r["B2"] = "Total", 1850
    ruta = tmp_path / "g.xlsx"
    lb.save(ruta)
    problemas = problemas_de_calculo(lb)
    assert any("Resumen'!B2" in p and "a mano" in p for p in problemas)
    assert any("repetida en C2, B5" in p for p in problemas)

    bien = Workbook()
    w = bien.active
    w["A1"], w["B1"], w["A2"], w["B2"], w["A3"], w["B3"] = "Renta", 1200, "Comida", 450, "Total", "=SUM(B1:B2)"
    assert problemas_de_calculo(bien) == []
    w["B3"] = "=SUM(B1:B3)"
    assert any("a sí misma" in p for p in problemas_de_calculo(bien))
