def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200
    d = r.json()
    assert d["estado"] == "ok" and d["host"] == "127.0.0.1" and d["puerto"] == 9100
    assert d["aws"] is False and d["ia_pagada"] is False


def test_portada(cliente):
    assert cliente.get("/").status_code == 200
