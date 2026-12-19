"""Decide bien entre crear un documento/diseño y pintar una imagen."""
import pytest

from mi_ia.cerebro import PIDE_IMAGEN, pide_documento
from mi_ia.texto import normalizar


@pytest.mark.parametrize("frase", [
    "crea un póster en PDF sobre los volcanes",
    "hazme un cartel sobre el reciclaje",
    "diseña una infografía sobre el sistema solar",
    "crea una presentación sobre la Revolución mexicana",
    "haz un informe en Word sobre el arte barroco",
    "genera un documento sobre la fotosíntesis",
])
def test_pide_documento(frase):
    assert pide_documento(normalizar(frase))


@pytest.mark.parametrize("frase", [
    "genera una imagen de un atardecer en la playa con palmeras",
    "dibuja un gato",
    "crea una imagen tipo póster de un dragón",
    "pinta un paisaje de montañas",
])
def test_pide_imagen(frase):
    n = normalizar(frase)
    assert not pide_documento(n)
    assert PIDE_IMAGEN.search(n)
