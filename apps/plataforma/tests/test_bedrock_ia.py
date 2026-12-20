"""Agente sobre Bedrock (Converse) y conteo de video que no inventa objetos. Todo con respuestas simuladas, sin IA real."""

import numpy as np
import pytest

from rohi import config
from rohi import inventario_video as INV
from rohi.db import DB


@pytest.fixture()
def db(tmp_path):
    d = DB(tmp_path / "t.db")
    d.inicializar(); d.set_config("reloj", "real")
    return d


class BedrockFalso:
    def __init__(self, guion):
        self.guion, self.pedidos = guion, []

    def converse(self, **kw):
        self.pedidos.append(kw)
        return self.guion[len(self.pedidos) - 1]


def test_modo_ia_con_bedrock_no_necesita_clave_de_anthropic(monkeypatch):
    monkeypatch.setattr(config, "MODO", "ia")
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "IA_PROVEEDOR", "bedrock")
    monkeypatch.setattr(config, "BEDROCK_LLM_MODELO", "global.anthropic.claude-sonnet-4-6")
    assert config.modo_ia_activo() and "Bedrock" in config.etiqueta_modo()
    monkeypatch.setattr(config, "IA_PROVEEDOR", "anthropic")
    assert not config.modo_ia_activo()


def test_filtro_descarta_confianza_baja_y_una_sola_foto():
    objetos = [{"tipo": "inodoro", "cantidad": 1, "confianza": "media", "fotos": [3]},
               {"tipo": "lavamanos", "cantidad": 1, "confianza": "alta", "fotos": [2]},
               {"tipo": "espejo", "cantidad": 1, "confianza": "baja", "fotos": [1, 2]},
               {"tipo": "basurero", "cantidad": 1, "confianza": "media", "fotos": []},
               {"tipo": "puerta", "cantidad": 1, "confianza": "media", "fotos": [0, 1]}]
    ok, fuera = INV.filtrar_objetos(objetos, 8)
    assert [o["tipo"] for o in ok] == ["lavamanos", "puerta"]
    assert {o["tipo"]: o["motivo"] for o in fuera} == {"inodoro": "visto en una sola foto", "espejo": "confianza baja",
                                                       "basurero": "sin foto que lo muestre"}


class MotorVisionFalso:
    """Conteo que "ve" un inodoro que no existe; la verificación lo niega."""
    modelo = "global.anthropic.claude-sonnet-4-6"
    nombre = "falso"

    def __init__(self):
        self.textos = []

    def consultar(self, imagenes, texto, max_tokens=2000):
        self.textos.append(texto)
        uso = {"input_tokens": 100, "output_tokens": 10}
        if "Para CADA foto" in texto:
            return {"fotos": [{"i": 0, "cartel": "Baño"}], "_uso": uso}
        if "verificacion" in texto:
            return {"verificacion": [{"tipo": "inodoro", "visible": "no"}, {"tipo": "lavamanos", "visible": "si"}], "_uso": uso}
        return {"sala": "BAÑO", "objetos": [
            {"tipo": "inodoro", "cantidad": 1, "confianza": "alta", "fotos": [0, 1]},
            {"tipo": "lavamanos", "cantidad": 2, "confianza": "alta", "fotos": [1, 2]}], "_uso": uso}


def test_analizar_verifica_y_descarta_lo_no_confirmado(db, tmp_path, monkeypatch):
    monkeypatch.setattr(INV, "CARPETA", tmp_path / "inv")
    fotos = [np.zeros((40, 60, 3), dtype=np.uint8) for _ in range(4)]
    monkeypatch.setattr(INV, "extraer_fotos", lambda ruta: (fotos, 4.0, [0.0, 1.0, 2.0, 3.0]))
    motor = MotorVisionFalso()
    inv = INV.analizar(db, motor, tmp_path / "v.mov", "prueba", "INV-test")
    bano = inv["salas"]["BAÑO"]
    assert [o["tipo"] for o in bano["objetos"]] == ["lavamanos"]
    assert bano["descartados"] == [{"tipo": "inodoro", "cantidad": 1, "motivo": "no confirmado en la verificación"}]
    assert "NUNCA deduzcas objetos por el tipo de sala" in motor.textos[1]
    assert inv["gasto"]["llamadas"] == 3


def test_si_la_vision_falla_en_todas_las_fotos_avisa_en_vez_de_inventario_vacio(db, tmp_path, monkeypatch):
    monkeypatch.setattr(INV, "CARPETA", tmp_path / "inv")
    fotos = [np.zeros((40, 60, 3), dtype=np.uint8) for _ in range(3)]
    monkeypatch.setattr(INV, "extraer_fotos", lambda ruta: (fotos, 3.0, [0.0, 1.0, 2.0]))

    class SinAcceso(MotorVisionFalso):
        def consultar(self, imagenes, texto, max_tokens=2000):
            raise RuntimeError("Model use case details have not been submitted")

    with pytest.raises(RuntimeError, match="no respondió en ninguna foto.*use case"):
        INV.analizar(db, SinAcceso(), tmp_path / "v.mov", "x", "INV-x")
