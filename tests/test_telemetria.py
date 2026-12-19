from types import SimpleNamespace

from mi_ia import telemetria


def test_lectura_con_modelo_cargado():
    mem = SimpleNamespace(total=16 * 2**30, available=4 * 2**30)
    d = telemetria.leer(mem, 23.4, get=lambda: {"models": [{"name": "qwen3.5:4b", "size": int(3.3 * 2**30)}]}, nube="")
    assert d == {"ram_total_gb": 16.0, "ram_libre_gb": 4.0, "ram_uso": 75, "cpu": 23, "ollama": True,
                 "modelo": {"nombre": "qwen3.5:4b", "gb": 3.3}, "nube": ""}


def test_ollama_apagado_o_sin_modelo():
    mem = SimpleNamespace(total=8 * 2**30, available=8 * 2**30)

    def apagado():
        raise OSError("sin conexión")

    assert telemetria.leer(mem, 0, get=apagado)["ollama"] is False
    d = telemetria.leer(mem, 0, get=lambda: {"models": []})
    assert d["ollama"] is True and d["modelo"] is None and d["ram_uso"] == 0


def test_la_nube_se_muestra_en_el_tablero():
    mem = SimpleNamespace(total=8 * 2**30, available=6 * 2**30)
    assert telemetria.leer(mem, 0, get=lambda: {"models": []}, nube="openai/gpt-4.1")["nube"] == "openai/gpt-4.1"
