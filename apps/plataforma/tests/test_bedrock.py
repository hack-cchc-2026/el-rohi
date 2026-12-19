"""Visión con Amazon Bedrock: con un cliente falso (los tests nunca llaman a AWS)."""
import json

import numpy as np

from faena import config, nube, uso_ia, semilla
from faena import dominio as D
from faena.db import DB
from faena.recorrido import recorrido as R


class BedrockFalso:
    def __init__(self, respuesta: dict, stop="end_turn"):
        self.respuesta, self.stop, self.llamadas = respuesta, stop, []

    def converse(self, **k):
        self.llamadas.append(k)
        return {"stopReason": self.stop,
                "output": {"message": {"role": "assistant", "content": [{"text": "```json\n" + json.dumps(self.respuesta) + "\n```"}]}},
                "usage": {"inputTokens": 1200, "outputTokens": 300, "totalTokens": 1500}}


def _cuadros(n=2):
    img = np.full((480, 640, 3), 120, np.uint8)
    return [R.Cuadro(indice=i, segundo=float(i), zona="BODEGA", imagen=img) for i in range(n)]


def test_bedrock_envia_fotos_y_devuelve_inventario_con_uso():
    falso = BedrockFalso({"zona": "BODEGA", "objetos": [{"tipo": "generador", "cantidad_min": 1, "cantidad_max": 1}]})
    motor = R.VisionBedrock("amazon.nova-lite-v1:0", 768, cliente=falso)
    res = motor.analizar("BODEGA", _cuadros(2))
    assert res["objetos"][0]["tipo"] == "generador"
    assert res["_uso"] == {"input_tokens": 1200, "output_tokens": 300}
    llamada = falso.llamadas[0]
    assert llamada["modelId"] == "amazon.nova-lite-v1:0"
    contenido = llamada["messages"][0]["content"]
    assert [c["image"]["format"] for c in contenido if "image" in c] == ["jpeg", "jpeg"]
    assert contenido[0]["image"]["source"]["bytes"][:3] == b"\xff\xd8\xff"     # JPEG en bytes, no base64
    assert "BODEGA" in contenido[-1]["text"]


def test_bedrock_respuesta_cortada_es_error():
    motor = R.VisionBedrock("amazon.nova-lite-v1:0", 768, cliente=BedrockFalso({"zona": "X", "objetos": []}, stop="max_tokens"))
    try:
        motor.analizar("X", _cuadros(1))
        assert False, "debió fallar"
    except ValueError as e:
        assert "incompleta" in str(e)


def test_gasto_de_bedrock_se_registra(tmp_path):
    d = DB(tmp_path / "f.db")
    semilla.cargar(d, entorno="operacion")
    g = uso_ia.Acumulador(d, "recorrido", "REC-1", "amazon.nova-lite-v1:0")
    g.sumar({"input_tokens": 1_000_000, "output_tokens": 1_000_000}, fotos=8)
    r = g.cerrar()
    assert r["usd"] == round(D.costo_ia_usd("amazon.nova-lite-v1:0", 1_000_000, 1_000_000), 5) == 0.3


def test_etiqueta_y_modelo_segun_proveedor(monkeypatch):
    monkeypatch.setattr(config, "VISION_PROVEEDOR", "bedrock")
    monkeypatch.setattr(config, "BEDROCK_MODELO", "amazon.nova-lite-v1:0")
    assert config.vision_real() and config.vision_modelo() == "amazon.nova-lite-v1:0"
    assert "Bedrock" in config.etiqueta_vision()
    monkeypatch.setattr(config, "VISION_PROVEEDOR", "mock")
    assert config.vision_modelo() == "mock" and "demo" in config.etiqueta_vision()


def test_prefijo_s3_con_carpetas_del_bucket_de_aws():
    assert nube.clave_s3("raw/empresa-001/obra-001", "operacion", "recorrido", "2026-12-19", "REC-1", "a.jpg") \
        == "raw/empresa-001/obra-001/operacion/recorrido/2026-12-19/REC-1/a.jpg"
