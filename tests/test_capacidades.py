"""Pruebas de razonamiento, imágenes, resumen y archivos (no necesitan el índice de Wikipedia)."""
import numpy as np
import pytest

import config
from mi_ia import archivos
from mi_ia.imagenes import analisis, editor, generador
from mi_ia.razon import razonar
from mi_ia.resumen import resumir


@pytest.mark.parametrize("texto, esperado", [
    ("cuánto es 2 + 3 * 4", "14"),
    ("15% de 340 más 2^10", "1 075"),
    ("resuelve x^2 - 5x + 6 = 0", "x₁ = 3"),
    ("2x + 3 = 11", "4"),
    ("convierte 72 km/h a m/s", "20 m/s"),
])
def test_razonamiento(texto, esperado):
    r = razonar(texto)
    assert r is not None and esperado in r.resultado


def test_no_es_problema():
    assert razonar("¿qué es la fotosíntesis?") is None


def test_dividir_entre_cero():
    assert razonar("10 / 0").tipo == "error"


def test_generador_entiende_y_pinta():
    plan = generador.entender("atardecer en las montañas con un lago, estilo acuarela", semilla=1)
    assert plan.momento == "atardecer" and {"montanas", "lago"} <= plan.elementos and plan.estilo == "acuarela"
    img, pasos = generador.generar("noche con luna y ciudad cuadrada", semilla=3)
    assert img.shape == (640, 640, 3) and 0 <= img.min() and img.max() <= 1 and pasos


@pytest.mark.parametrize("orden, nombre", [
    ("hazla blanco y negro", "Blanco y negro"), ("ponle viñeta", "Viñeta"), ("invierte los colores", "invertidos"),
    ("desenfócala", "Desenfoque"), ("hazla acuarela", "acuarela"),
])
def test_editor_interpreta(orden, nombre):
    nombres = [n for _, n in editor.interpretar(orden)]
    assert len(nombres) == 1 and nombre in nombres[0]


def test_editor_gira_y_redimensiona():
    img = np.random.default_rng(0).random((40, 60, 3)).astype(np.float32)
    girada, _ = editor.aplicar(img, "gírala 90 grados")
    peque, _ = editor.aplicar(img, "redimensiona a 30x20")
    assert girada.shape == (60, 40, 3) and peque.shape == (20, 30, 3)


def test_analisis_colores():
    img = np.zeros((50, 50, 3), np.float32)
    img[:, :25] = (1, 0, 0)
    inf = analisis.analizar(img)
    nombres = {c["nombre"] for c in inf.colores}
    assert "rojo" in nombres and "negro" in nombres


def test_resumen_elige_ideas():
    texto = ("El sol es una estrella. El sol da luz y calor a la Tierra. Las plantas usan la luz del sol. "
             "Mi gato duerme mucho. La Tierra gira alrededor del sol en un año.")
    frases, info = resumir(texto, n=2)
    assert len(frases) == 2 and info["oraciones"] == 5


def test_archivos_crear_y_abrir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ARCHIVOS", tmp_path)
    meta = archivos.crear("Prueba", "# Prueba\n\nHola **mundo**.", "docx")
    assert meta["nombre"] == "Prueba.docx"
    contenido = archivos.abrir(meta["id"])
    assert "Hola mundo" in contenido.texto
    assert archivos.ruta_de("../../secreto.txt") is None
    with pytest.raises(ValueError):
        archivos.guardar("virus.exe", b"x")
