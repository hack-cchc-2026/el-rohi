"""Cámara del iPhone: página /camara, subida del recorrido en modo demo (sin IA) y acceso por la wifi con código."""
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from starlette.testclient import TestClient

from faena import acceso_movil, config
from faena import inventario_video as INV

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    from faena import app as A
    from faena import semilla
    from faena.db import DB
    d = DB(tmp_path / "f.db")
    semilla.cargar(d, entorno="operacion")
    monkeypatch.setattr(A, "db", d)                 # nunca la base real de datos/
    monkeypatch.setattr(INV, "CARPETA", tmp_path / "inventarios")
    monkeypatch.setattr(config, "PLATAFORMA_LAN", False)
    monkeypatch.setattr(config, "CODIGO_ACCESO", "c0d1g0")
    return TestClient(A.app)            # sin "with": no arranca el monitor ni toca la base de la demo


def _video(ruta: Path, segundos: int = 12) -> Path:
    w = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), 5, (160, 120))
    for k in range(5 * segundos):
        w.write(np.full((120, 160, 3), (k * 4) % 255, np.uint8))
    w.release()
    return ruta


def test_lan_apagado_por_defecto():
    env = {k: v for k, v in os.environ.items() if k not in ("FAENA_PLATAFORMA_LAN", "FAENA_HOST", "FAENA_CODIGO_ACCESO")}
    env["FAENA_DB"] = os.devnull
    salida = subprocess.check_output([sys.executable, "-c", "from faena import config; print(config.PLATAFORMA_LAN, config.HOST)"],
                                     cwd=RAIZ, env=env, text=True)
    assert salida.split() == ["False", "127.0.0.1"]
    env["FAENA_PLATAFORMA_LAN"] = "1"
    salida = subprocess.check_output([sys.executable, "-c", "from faena import config; print(config.PLATAFORMA_LAN, config.HOST, len(config.CODIGO_ACCESO))"],
                                     cwd=RAIZ, env=env, text=True)
    assert salida.split() == ["True", "0.0.0.0", "8"]


def test_sin_lan_todo_queda_abierto_como_antes(cliente):
    r = cliente.get("/camara")
    assert r.status_code == 200 and "Grabar recorrido" in r.text and 'capture="environment"' in r.text
    assert cliente.get("/api/inventario").status_code == 200


def test_lan_exige_codigo_y_lo_guarda_en_cookie(cliente, monkeypatch):
    monkeypatch.setattr(config, "PLATAFORMA_LAN", True)
    assert cliente.get("/camara").status_code == 401                     # el cliente de pruebas no es 127.0.0.1
    assert cliente.get("/api/inventario").status_code == 401
    assert cliente.get("/camara?codigo=otro").status_code == 401
    r = cliente.get("/camara?codigo=c0d1g0", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/camara"   # el código se quita de la URL
    assert "HttpOnly" in r.headers["set-cookie"]
    assert cliente.get("/camara").status_code == 200                     # ahora con la cookie
    assert cliente.get("/api/inventario").status_code == 200
    # el código y el QR solo se entregan al Mac, aunque el teléfono ya tenga la cookie
    assert cliente.get("/api/acceso-movil").status_code == 403


def test_el_mac_entra_sin_codigo(cliente, monkeypatch):
    monkeypatch.setattr(config, "PLATAFORMA_LAN", True)
    monkeypatch.setattr(acceso_movil, "ip_lan", lambda: "192.168.1.20")
    from faena import app as A
    local = TestClient(A.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8874")
    assert local.get("/camara").status_code == 200
    r = local.get("/api/acceso-movil").json()
    assert r["url"] == f"http://192.168.1.20:{config.PORT}/camara?codigo=c0d1g0"
    assert r["qr_svg"].lstrip().startswith("<?xml") or "<svg" in r["qr_svg"]


def test_tunel_por_127_0_0_1_igual_exige_codigo(cliente, monkeypatch):
    monkeypatch.setattr(config, "PLATAFORMA_LAN", True)
    from faena import app as A
    tunel = TestClient(A.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8874")
    for cab in ({"cf-connecting-ip": "203.0.113.9"}, {"x-forwarded-for": "203.0.113.9"}):
        assert tunel.get("/camara", headers=cab).status_code == 401
        assert tunel.get("/api/inventario", headers=cab).status_code == 401
        assert tunel.get("/api/acceso-movil", headers=cab).status_code in (401, 403)
    assert tunel.get("/camara", headers={"host": "algo.trycloudflare.com"}).status_code == 401
    r = tunel.get("/camara?codigo=c0d1g0", headers={"cf-connecting-ip": "203.0.113.9", "x-forwarded-proto": "https"},
                  follow_redirects=False)
    assert r.status_code == 303
    assert "Secure" in r.headers["set-cookie"]


def test_acceso_movil_sin_lan_explica_como_activarlo(cliente):
    from faena import app as A
    r = TestClient(A.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8874").get("/api/acceso-movil").json()
    assert r["lan"] is False and "FAENA_PLATAFORMA_LAN=1" in r["como_activar"]


def test_subida_desde_el_iphone_en_modo_demo(cliente, tmp_path):
    ruta = _video(tmp_path / "IMG_0001.MOV")
    with ruta.open("rb") as f:
        r = cliente.post("/api/inventario/video", files={"video": ("IMG_0001.MOV", f, "video/quicktime")},
                         data={"nombre": "Recorrido 2026-12-19 08:00"})
    assert r.status_code == 200, r.text
    a = r.json()
    assert "MODO DEMO" in a["motor"] and a["gasto"]["usd"] == 0
    assert a["es_base"] is True and a["comparacion"] is None              # el primero queda como base
    assert set(a["salas"]) == {"SALA DE TRABAJO", "SALA DE DESCANSO", "BAÑO"}
    assert (INV.CARPETA / a["id"] / "video.mov").exists()
    with ruta.open("rb") as f:
        b = cliente.post("/api/inventario/video", files={"video": ("IMG_0002.MOV", f, "video/quicktime")},
                         data={"nombre": "Recorrido 2026-12-20 08:00"}).json()
    assert b["es_base"] is False and b["comparacion"]["base"]["id"] == a["id"]


def test_motor_demo_es_repetible_por_video():
    a, b = INV.MotorDemo("INV-1"), INV.MotorDemo("INV-1")
    texto = INV.PROMPT_CONTEO.format(n=1, sala="SALA DE TRABAJO", catalogo="")
    assert a.consultar([None], texto) == b.consultar([None], texto)
    carteles = INV.MotorDemo().consultar([None] * 10, INV.PROMPT_CARTELES.format(n=10))["fotos"]
    assert [f["cartel"] for f in carteles if f["cartel"]] == ["Sala de trabajo", "Sala de descanso", "Baño"]
