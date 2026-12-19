import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from modo_pro.nucleo.config import Config  # noqa: E402
from modo_pro.nucleo.permisos import Politica, siempre_si  # noqa: E402


@pytest.fixture(autouse=True)
def _sin_cuenta_real(monkeypatch):
    """Las pruebas nunca usan la sesión real de GitHub CLI ni las llaves de la nube de esta PC."""
    monkeypatch.setenv("MI_IA_SIN_GH", "1")
    monkeypatch.delenv("MI_IA_OPENROUTER_KEY", raising=False)


@pytest.fixture
def config(tmp_path):
    return Config(datos=str(tmp_path / "datos"), max_minutos=10)


@pytest.fixture
def politica(tmp_path):
    return Politica([str(tmp_path)], siempre_si)
