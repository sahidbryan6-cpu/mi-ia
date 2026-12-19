"""Pruebas de las piezas de lógica pura (se ejecutan con: python -m pytest)."""
import sys
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mi_ia import texto  # noqa: E402
from mi_ia.bpe import BPE  # noqa: E402
from mi_ia.buscador import columnas_y_frecuencias, pesos_bm25  # noqa: E402
from mi_ia.corpus import es_desambiguacion, parrafos, pasajes  # noqa: E402
from mi_ia.intenciones import RedIntenciones, matriz  # noqa: E402
from mi_ia.lector import extraer_tema, tipo_pregunta  # noqa: E402


# ---------- texto ----------
def test_normalizar_quita_acentos_y_conserva_ñ():
    assert texto.normalizar("Canción ÑANDÚ") == "cancion ñandu"


@pytest.mark.parametrize("plural,singular", [("casas", "casa"), ("luces", "luz"), ("papeles", "papel"),
                                              ("ciudades", "ciudad"), ("canciones", "cancion"), ("clases", "clase")])
def test_raiz_une_singular_y_plural(plural, singular):
    assert texto.raiz(plural) == texto.raiz(singular)


def test_terminos_quita_palabras_vacias():
    assert texto.terminos("¿Qué es la fotosíntesis?") == ["fotosintesis"]


def test_oraciones_no_corta_en_abreviaturas():
    o = texto.oraciones("El Dr. Pérez llegó en 1990. Luego se fue. EE. UU. es un país.")
    assert o == ["El Dr. Pérez llegó en 1990.", "Luego se fue.", "EE. UU. es un país."]


# ---------- corpus ----------
def test_parrafos_corta_secciones_finales_y_titulos():
    art = "Texto principal del artículo con suficiente largo para quedarse.\nHistoria\n" \
          "Otro párrafo largo que también debe quedarse en el resultado.\nReferencias\nBasura que no sirve para nada aquí."
    assert parrafos(art) == ["Texto principal del artículo con suficiente largo para quedarse.",
                             "Otro párrafo largo que también debe quedarse en el resultado."]


def test_pasajes_agrupa_oraciones_y_respeta_maximo():
    pars = ["Una oración corta. " * 30]
    trozos = pasajes(pars, palabras_por_pasaje=20, maximo=2)
    assert len(trozos) == 2
    assert all(t.endswith(".") for t in trozos)


def test_desambiguacion():
    assert es_desambiguacion("Mercurio puede referirse a: el planeta…")
    assert not es_desambiguacion("Mercurio es el planeta más cercano al Sol.")


# ---------- buscador ----------
def test_bm25_premia_al_documento_que_contiene_el_termino():
    docs = ["el gato duerme en la casa", "el perro corre en el parque", "un gato y otro gato juegan"]
    filas, cols, tfs, largos = [], [], [], []
    for i, d in enumerate(docs):
        c, tf = columnas_y_frecuencias(d)
        filas += [i] * len(c)
        cols.append(c)
        tfs.append(tf)
        largos.append(tf.sum())
    m, idf = pesos_bm25(np.array(filas), np.concatenate(cols), np.concatenate(tfs), np.array(largos), len(docs))
    c_gato, _ = columnas_y_frecuencias("gato")
    puntos = np.asarray(m[:, c_gato].sum(axis=1)).ravel()
    assert puntos[1] == 0
    assert puntos[2] > puntos[0] > 0  # más repeticiones → más puntos
    assert isinstance(m, sparse.csc_matrix)
    assert idf[c_gato[0]] > 0


# ---------- lector ----------
@pytest.mark.parametrize("pregunta,tema", [
    ("¿Qué es la fotosíntesis?", "fotosíntesis"),
    ("¿Quién fue Simón Bolívar?", "Simón Bolívar"),
    ("Háblame de los incas", "incas"),
    ("¿Cuándo empezó la guerra?", None),
])
def test_extraer_tema(pregunta, tema):
    assert extraer_tema(pregunta) == tema


@pytest.mark.parametrize("pregunta,tipo", [("¿Cuándo nació?", "cuando"), ("¿Quién pintó la Mona Lisa?", "quien"),
                                           ("¿Cuántos planetas hay?", "cuanto"), ("¿Qué es el ADN?", "que"),
                                           ("fotosíntesis", "otra")])
def test_tipo_pregunta(pregunta, tipo):
    assert tipo_pregunta(pregunta) == tipo


# ---------- BPE ----------
def test_bpe_codifica_y_decodifica_sin_perder_nada():
    muestra = "La casa es grande. Las casas son grandes. Canción, ñandú y 2024 🚀. " * 20
    bpe = BPE.entrenar(muestra, vocab=300)
    for frase in ["La casa es grande.", "Texto nuevo con ñ y tildes: acción", "emoji 🚀 y números 12345"]:
        ids = bpe.codificar(frase)
        assert bpe.decodificar(ids) == frase
    assert len(bpe.codificar("casas")) < len("casas".encode())  # aprendió a unir


def test_bpe_guardar_y_cargar(tmp_path):
    bpe = BPE.entrenar("hola hola hola mundo mundo " * 10, vocab=270)
    ruta = tmp_path / "bpe.json"
    bpe.guardar(ruta)
    otra = BPE.cargar(ruta)
    assert otra.codificar("hola mundo") == bpe.codificar("hola mundo")


# ---------- red de intenciones ----------
def test_red_intenciones_aprende_un_problema_simple():
    ejemplos = [(t, 0) for t in ["hola", "buenas", "hola amigo", "buenos días"]] + \
               [(t, 1) for t in ["adiós", "chao", "hasta luego", "nos vemos"]]
    X, y = matriz(ejemplos)
    red = RedIntenciones(["saludo", "despedida"])
    perdida = red.entrenar(X, y, epocas=200)
    assert perdida < 0.1
    assert red.predecir("hola, buenas")[0] == "saludo"
    assert red.predecir("chao, nos vemos")[0] == "despedida"
