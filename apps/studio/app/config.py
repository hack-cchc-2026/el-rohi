"""Rutas y parámetros de FAENA Dataset Studio. Todo es local: no hay servicios externos ni claves."""
from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("FDS_DATA", RAIZ / "data"))
ORIGINALES = DATA / "imagenes_originales"      # copias intactas (nunca se modifican)
MINIATURAS = DATA / "miniaturas"
PREDICCIONES = DATA / "predicciones_importadas"  # JSON originales de los modelos, copiados tal cual
ANOTACIONES = DATA / "anotaciones"
DB_PATH = Path(os.environ.get("FDS_DB", DATA / "studio.db"))
EXPORTS = Path(os.environ.get("FDS_EXPORTS", RAIZ / "exports"))
DATASETS = RAIZ / "datasets"
CATALOGO = RAIZ / "catalogo"
WEB = RAIZ / "web"

HOST = "127.0.0.1"          # solo este Mac: nunca 0.0.0.0
PORT = int(os.environ.get("FDS_PORT", "9100"))
VERSION = "0.1.0"
EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
EXTENSIONES_VIDEO = {".mp4", ".mov", ".m4v", ".avi", ".mkv", ".webm"}


def asegurar_carpetas() -> None:
    for p in (DATA, ORIGINALES, MINIATURAS, PREDICCIONES, ANOTACIONES, EXPORTS, DATASETS):
        p.mkdir(parents=True, exist_ok=True)
