"""SQLite de Dataset Studio. Un solo archivo (data/studio.db). Las filas nunca se borran físicamente:
las anotaciones eliminadas quedan con eliminado=1 y todo cambio queda en `historial`."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS imagenes (
  id TEXT PRIMARY KEY, sha256 TEXT UNIQUE, archivo TEXT, nombre_original TEXT, ancho INTEGER, alto INTEGER,
  empresa TEXT, obra TEXT, zona TEXT, categoria TEXT,
  grupo_escena TEXT,                 -- secuencia/pila/escena/video: nunca se reparte entre train y test
  video_origen TEXT, cuadro INTEGER, procedencia TEXT, licencia TEXT,
  calidad_imagen TEXT, angulo TEXT, distancia_m REAL, iluminacion TEXT,
  estado TEXT DEFAULT 'SIN_ETIQUETAR', notas TEXT, creado TEXT, modificado TEXT, modificado_por TEXT);
CREATE TABLE IF NOT EXISTS anotaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, imagen_id TEXT, sesion_id INTEGER, anotador TEXT,
  clase_id TEXT, tipo_objeto TEXT, geometria TEXT,         -- bbox | poligono | punto
  bbox TEXT, poligono TEXT, punto TEXT,                     -- JSON, píxeles de la imagen ORIGINAL completa
  oculto INTEGER DEFAULT 0, truncado INTEGER DEFAULT 0, oclusion_pct REAL,
  cantidad INTEGER DEFAULT 1, cantidad_desconocida INTEGER DEFAULT 0, instancia TEXT, notas TEXT,
  eliminado INTEGER DEFAULT 0, creado TEXT, modificado TEXT, modificado_por TEXT);
CREATE TABLE IF NOT EXISTS sesiones (            -- una pasada de anotación/conteo de una persona sobre una imagen
  id INTEGER PRIMARY KEY AUTOINCREMENT, imagen_id TEXT, anotador TEXT, clase_id TEXT,
  region TEXT,                                   -- JSON [x1,y1,x2,y2] en píxeles originales, o NULL = imagen completa
  ciego INTEGER DEFAULT 1, predicciones_vistas INTEGER DEFAULT 0, vio_predicciones_en TEXT,
  estado TEXT DEFAULT 'EN_CURSO', iniciada TEXT, cerrada TEXT);
CREATE TABLE IF NOT EXISTS conteos (             -- ground truth de conteo por imagen + material + región
  id INTEGER PRIMARY KEY AUTOINCREMENT, imagen_id TEXT, sesion_id INTEGER, clase_id TEXT, region TEXT,
  cantidad_fisica_confirmada INTEGER, cantidad_visible_confirmada INTEGER, cantidad_estimada INTEGER,
  objetos_ocultos INTEGER, oclusion_pct REAL, anotador TEXT, revisor TEXT, ciego INTEGER,
  origen TEXT DEFAULT 'humano',                  -- humano | importado (nunca 'modelo')
  estado TEXT DEFAULT 'ETIQUETADO', notas TEXT, creado TEXT, modificado TEXT, modificado_por TEXT);
CREATE TABLE IF NOT EXISTS lotes_prediccion (
  id TEXT PRIMARY KEY, modelo TEXT, version TEXT, archivo TEXT, sha256 TEXT, formato TEXT,
  imagen_id TEXT, region TEXT, importado TEXT, notas TEXT);
CREATE TABLE IF NOT EXISTS predicciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, lote_id TEXT, imagen_id TEXT, modelo TEXT, version TEXT,
  etiqueta TEXT, clase_id TEXT, salida TEXT,     -- conteo | bbox | mascara
  region TEXT,                                   -- alcance espacial de la predicción (NULL = imagen completa)
  cantidad INTEGER, bbox TEXT, poligono TEXT, score REAL, crudo TEXT);
CREATE TABLE IF NOT EXISTS evaluaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, modelo TEXT, version TEXT, dataset_version TEXT,
  clase_id TEXT, parametros TEXT, resultado TEXT);
CREATE TABLE IF NOT EXISTS historial (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, usuario TEXT, tabla TEXT, registro TEXT, accion TEXT,
  antes TEXT, despues TEXT);
CREATE INDEX IF NOT EXISTS ix_anot_img ON anotaciones(imagen_id);
CREATE INDEX IF NOT EXISTS ix_pred_img ON predicciones(imagen_id);
CREATE INDEX IF NOT EXISTS ix_conteo_img ON conteos(imagen_id);
"""


def ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class DB:
    def __init__(self, ruta: Path):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta = ruta
        self._lock = threading.RLock()
        self.con = sqlite3.connect(str(ruta), check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript(ESQUEMA)
        self.con.commit()

    def q(self, sql: str, args: tuple | list = ()) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.con.execute(sql, args).fetchall()]

    def uno(self, sql: str, args: tuple | list = ()) -> dict | None:
        r = self.q(sql, args)
        return r[0] if r else None

    def ex(self, sql: str, args: tuple | list = ()) -> int:
        with self._lock:
            cur = self.con.execute(sql, args)
            self.con.commit()
            return cur.lastrowid

    def registrar(self, usuario: str, tabla: str, registro, accion: str, antes=None, despues=None) -> None:
        self.ex("INSERT INTO historial (fecha, usuario, tabla, registro, accion, antes, despues) VALUES (?,?,?,?,?,?,?)",
                (ahora(), usuario or "desconocido", tabla, str(registro), accion,
                 json.dumps(antes, ensure_ascii=False, default=str) if antes is not None else None,
                 json.dumps(despues, ensure_ascii=False, default=str) if despues is not None else None))
