"""Control de gasto en IA: precios de lista."""
import pytest

from rohi import dominio as D


def test_costo_ia_con_precios_de_lista():
    assert D.costo_ia_usd("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)
    assert D.costo_ia_usd("claude-haiku-5-5", 40_000, 2_000) == pytest.approx(0.005)
    assert D.costo_ia_usd("modelo-desconocido", 10, 10) is None      # no se inventa un precio

