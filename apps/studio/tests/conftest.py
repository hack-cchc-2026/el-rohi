"""Cada test usa una carpeta de datos temporal: nunca toca data/ real."""
import importlib

import pytest


@pytest.fixture()
def cliente(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DATA", tmp_path / "data")
    monkeypatch.setattr(config, "ORIGINALES", tmp_path / "data" / "imagenes_originales")
    monkeypatch.setattr(config, "MINIATURAS", tmp_path / "data" / "miniaturas")
    monkeypatch.setattr(config, "PREDICCIONES", tmp_path / "data" / "predicciones_importadas")
    monkeypatch.setattr(config, "ANOTACIONES", tmp_path / "data" / "anotaciones")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "data" / "studio.db")
    monkeypatch.setattr(config, "EXPORTS", tmp_path / "exports")
    config.asegurar_carpetas()
    from app import main
    main.reiniciar_db()
    from fastapi.testclient import TestClient
    yield TestClient(main.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:9100")   # como el propio Mac
    main.reiniciar_db()
