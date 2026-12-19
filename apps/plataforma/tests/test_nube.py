"""Respaldo de fotos en S3: cola, reintentos y huella SHA-256 (con un cliente S3 falso: nunca se llama a AWS)."""
import pytest

from faena import config, nube, semilla
from faena.db import DB
from faena.eventos import verificar_cadena


class S3Falso:
    def __init__(self, fallar=False):
        self.objetos, self.fallar = {}, fallar

    def put_object(self, **k):
        if self.fallar:
            raise ConnectionError("sin internet")
        self.objetos[k["Key"]] = k


@pytest.fixture()
def op(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "S3_BUCKET", "bucket-prueba")
    d = DB(tmp_path / "faena.db")
    semilla.cargar(d, entorno="operacion")
    return d


def test_clave_ordenada_y_sin_acentos():
    assert nube.clave_s3("Condominio Los Robles (obra ficticia)", "operacion", "camara", "2026-12-19", "CAM-BODEGA",
                         "2026-12-19.jpg") == "condominio-los-robles-obra-ficticia/operacion/camara/2026-12-19/CAM-BODEGA/2026-12-19.jpg"


def test_apagada_sin_configuracion(op, monkeypatch):
    monkeypatch.setattr(config, "S3_BUCKET", "")
    assert nube.subir_pendientes(op) == {"estado": "apagada"}
    assert nube.estado(op)["configurada"] is False


def test_sube_fotos_de_camara_con_huella(op):
    s3 = S3Falso()
    r = nube.subir_pendientes(op, cliente=s3)
    n = op.uno("SELECT COUNT(*) n FROM camara_fotos")["n"]
    assert r["subidas"] == n > 0 and r["errores"] == 0
    obj = next(iter(s3.objetos.values()))
    assert obj["Bucket"] == "bucket-prueba" and obj["ServerSideEncryption"] == "AES256"
    assert obj["Metadata"]["sha256"] == nube.huella(obj["Body"])
    assert nube.subir_pendientes(op, cliente=s3)["estado"] == "al_dia"       # nunca se sube dos veces
    assert verificar_cadena(op)["integra"]


def test_sin_internet_queda_pendiente_y_reintenta(op):
    r = nube.subir_pendientes(op, cliente=S3Falso(fallar=True))
    assert r["subidas"] == 0 and r["errores"] > 0
    assert nube.estado(op)["pendientes"] == r["errores"]
    assert nube.subir_pendientes(op, cliente=S3Falso())["errores"] == 0
    assert nube.estado(op)["pendientes"] == 0


def test_evidencia_de_recorrido_entra_a_la_cola(op, tmp_path):
    foto = tmp_path / "BODEGA_00.jpg"
    foto.write_bytes(b"\xff\xd8jpeg")
    nube.encolar(op, foto, "recorrido", "2026-12-19", "REC-1")
    nube.encolar(op, foto, "recorrido", "2026-12-19", "REC-1")             # repetir no duplica
    s3 = S3Falso()
    nube.subir_pendientes(op, cliente=s3)
    assert any(k.endswith("/recorrido/2026-12-19/REC-1/BODEGA_00.jpg") for k in s3.objetos)
