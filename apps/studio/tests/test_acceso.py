"""Acceso desde otro teléfono por un túnel: el Mac entra directo, lo de afuera necesita el código."""
from fastapi.testclient import TestClient


def _mac(app):
    return TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8876")


def test_mac_entra_sin_codigo(cliente, monkeypatch):
    monkeypatch.setenv("FDS_CODIGO_ACCESO", "c0d1g0")
    from app import main
    assert _mac(main.app).get("/health").status_code == 200


def test_tunel_sin_codigo_configurado_se_rechaza(cliente, monkeypatch):
    monkeypatch.delenv("FDS_CODIGO_ACCESO", raising=False)
    from app import main
    r = _mac(main.app).get("/", headers={"cf-connecting-ip": "203.0.113.9"})
    assert r.status_code == 403


def test_tunel_pide_codigo_y_lo_guarda_en_cookie(cliente, monkeypatch):
    monkeypatch.setenv("FDS_CODIGO_ACCESO", "c0d1g0")
    from app import main
    t = _mac(main.app)
    tunel = {"cf-connecting-ip": "203.0.113.9", "x-forwarded-proto": "https"}
    for ruta in ("/", "/health", "/api/v1/classes"):
        assert t.get(ruta, headers=tunel).status_code == 401
    assert t.get("/", headers={"host": "algo.trycloudflare.com"}).status_code == 401
    assert t.get("/?codigo=otro", headers=tunel).status_code == 401
    r = t.get("/?codigo=c0d1g0", headers=tunel, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert "HttpOnly" in r.headers["set-cookie"] and "Secure" in r.headers["set-cookie"]
    con_cookie = {**tunel, "cookie": "fds_acceso=c0d1g0"}          # el teléfono la reenvía por https
    assert t.get("/health", headers=con_cookie).status_code == 200
    assert t.get("/health", headers={**tunel, "cookie": "fds_acceso=otro"}).status_code == 401
