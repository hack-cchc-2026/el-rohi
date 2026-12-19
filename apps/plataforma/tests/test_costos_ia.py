"""Control de gasto en IA y zona elegida a mano (sin cartel QR)."""
import numpy as np
import pytest

from faena import config, semilla, uso_ia
from faena import dominio as D
from faena import recorrido_svc as S
from faena.agente import AgenteIA
from faena.db import DB
from faena.recorrido import recorrido as R


@pytest.fixture()
def op(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "CARPETA", tmp_path / "recorridos")
    d = DB(tmp_path / "faena.db")
    semilla.cargar(d, entorno="operacion")
    return d


def test_costo_ia_con_precios_de_lista():
    assert D.costo_ia_usd("claude-sonnet-5-5", 1_000_000, 100_000) == pytest.approx(3.0)
    assert D.costo_ia_usd("claude-haiku-5-5", 40_000, 2_000) == pytest.approx(0.005)
    assert D.costo_ia_usd("modelo-desconocido", 10, 10) is None      # no se inventa un precio


def test_reparto_de_fotos_respeta_topes():
    assert D.repartir_fotos({"A": 10, "B": 3, "C": 10}, 8, 15) == {"A": 8, "B": 3, "C": 4}
    assert D.repartir_fotos({"A": 5}, 8, 0) == {"A": 0}


def _cuadros_sin_qr(n=6):
    rng = np.random.default_rng(1)
    return [R.Cuadro(i, i * 1.5, R.ZONA_SIN_QR, rng.integers(0, 255, (120, 160, 3), dtype=np.uint8)) for i in range(n)]


def test_video_sin_qr_usa_la_zona_elegida(op, monkeypatch, tmp_path):
    monkeypatch.setattr(R, "extraer_cuadros", lambda *a: _cuadros_sin_qr())
    sin = S.analizar_video(op, tmp_path / "v.mp4", "REC-1")
    assert sin["zonas"] == [] and sin["fotos_sin_zona"] == 6        # sin zona no se gasta en analizar
    con = S.analizar_video(op, tmp_path / "v.mp4", "REC-2", zona="bodega")
    assert con["zonas"] == ["BODEGA"] and con["fotos_sin_zona"] == 0
    assert any(a["tipo"] == "equipo_arrendado_ocioso" for a in con["alertas"])
    assert con["costo"]["modelo"] == "mock" and con["costo"]["usd"] == 0


def test_tope_de_fotos_del_recorrido(op, monkeypatch, tmp_path):
    monkeypatch.setattr(R, "extraer_cuadros", lambda *a: _cuadros_sin_qr())
    monkeypatch.setattr(config, "VISION_FOTOS_RECORRIDO", 0)
    r = S.analizar_video(op, tmp_path / "v.mp4", "REC-3", zona="BODEGA")
    assert r["zonas"] == [] and r["zonas_con_error"]["BODEGA"] == S.TOPE_FOTOS and r["alertas"] == []


def test_vivo_zona_elegida_en_el_celular(op):
    s = S.SesionVivo(op)
    assert s.fijar_zona("bodega")["zona_actual"] == "BODEGA"
    assert s.fijar_zona("")["error"]


def test_pregunta_registra_su_costo_y_respeta_el_tope(op, monkeypatch):
    ag = AgenteIA(op)
    resp = {"content": [{"type": "text", "text": "Listo."}], "stop_reason": "end_turn",
            "usage": {"input_tokens": 10_000, "output_tokens": 1_000}}
    monkeypatch.setattr(ag, "_llamar", lambda *a: resp)
    r = ag.procesar("María González", "hola", "t1")
    assert r["costo"]["usd"] == pytest.approx(D.costo_ia_usd(config.llm_modelo(), 10_000, 1_000), abs=1e-5)
    mes = uso_ia.resumen_mes(op)
    assert mes["por_origen"]["chat"]["veces"] == 1 and not mes["tope_alcanzado"]
    monkeypatch.setattr(config, "IA_TOPE_MES_USD", 0.0001)
    r2 = ag.procesar("María González", "otra", "t1")
    assert r2["respuesta"] == uso_ia.MENSAJE_TOPE
