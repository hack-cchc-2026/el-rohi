"""Los tests nunca llaman a la API real, aunque el .env local tenga la IA activada (costo y resultados repetibles)."""
import pytest

from faena import config


@pytest.fixture(autouse=True)
def _sin_ia_real(monkeypatch):
    monkeypatch.setattr(config, "MODO", "demo")
    monkeypatch.setattr(config, "VISION_PROVEEDOR", "mock")
    monkeypatch.setattr(config, "IA_PROVEEDOR", "anthropic")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "S3_BUCKET", "")          # nunca se sube nada a AWS desde los tests
