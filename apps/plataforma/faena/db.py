"""Base de datos SQLite (demo). Esquema simple y migrable a PostgreSQL."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS config (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS obra (
  id TEXT PRIMARY KEY, nombre TEXT, region TEXT, comuna TEXT, direccion TEXT, lat REAL, lon REAL, es_simulado INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS usuarios (
  id TEXT PRIMARY KEY, nombre TEXT, rol TEXT, telefono TEXT, partida_habitual TEXT);

CREATE TABLE IF NOT EXISTS partidas (
  codigo TEXT PRIMARY KEY, nombre TEXT, unidad TEXT, requiere_suministro INTEGER, justificacion_sin_suministro TEXT,
  estado TEXT, fecha_termino TEXT, zona TEXT, alias TEXT);

CREATE TABLE IF NOT EXISTS materiales (
  codigo TEXT PRIMARY KEY, nombre TEXT, especificacion TEXT, unidad TEXT, categoria TEXT, sinonimos TEXT,
  precio_ref REAL, control_recorrido INTEGER DEFAULT 0);

CREATE TABLE IF NOT EXISTS matriz (
  material TEXT, partida TEXT, cantidad_presupuestada REAL, perdida REAL, PRIMARY KEY (material, partida));

CREATE TABLE IF NOT EXISTS proveedores (
  id TEXT PRIMARY KEY, razon_social TEXT, rut TEXT, comuna TEXT, lat REAL, lon REAL, categorias TEXT,
  contacto TEXT, email TEXT, telefono TEXT, flete_fijo REAL, flete_km REAL, despacho_gratis_desde REAL,
  plazo_habitual INTEGER, cumplimiento REAL, es_simulado INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS prov_mat (
  proveedor_id TEXT, material TEXT, precio REAL, plazo_dias INTEGER, capacidad REAL, vigente_hasta TEXT,
  PRIMARY KEY (proveedor_id, material));

CREATE TABLE IF NOT EXISTS movimientos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, tipo TEXT, material TEXT, cantidad REAL, partida TEXT,
  responsable TEXT, referencia TEXT);

CREATE TABLE IF NOT EXISTS reservas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, material TEXT, partida TEXT, cantidad REAL, linea_id INTEGER,
  estado TEXT DEFAULT 'activa', fecha TEXT);

CREATE TABLE IF NOT EXISTS solicitudes (
  id TEXT PRIMARY KEY, fecha TEXT, solicitante TEXT, partida TEXT, texto_original TEXT, estado TEXT, prioridad TEXT,
  es_simulado INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS solicitud_lineas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, solicitud_id TEXT, material TEXT, cantidad REAL, fecha_requerida TEXT,
  partida TEXT, estado TEXT, cantidad_reservada REAL DEFAULT 0, cantidad_comprar REAL DEFAULT 0,
  clasificacion TEXT, referencia TEXT);

CREATE TABLE IF NOT EXISTS cotizaciones (
  id TEXT PRIMARY KEY, solicitud_id TEXT, proveedor_id TEXT, fecha TEXT, vigencia TEXT, plazo_dias INTEGER,
  flete REAL, estado TEXT);

CREATE TABLE IF NOT EXISTS cotizacion_lineas (
  cotizacion_id TEXT, material TEXT, cantidad REAL, precio REAL);

CREATE TABLE IF NOT EXISTS ordenes_compra (
  id TEXT PRIMARY KEY, proveedor_id TEXT, solicitud_id TEXT, fecha TEXT, fecha_entrega TEXT, confirmada INTEGER,
  estado TEXT, neto REAL, flete REAL, autorizacion TEXT);

CREATE TABLE IF NOT EXISTS oc_lineas (
  oc_id TEXT, material TEXT, cantidad REAL, precio REAL, recibida REAL DEFAULT 0, partida TEXT, linea_id INTEGER);

CREATE TABLE IF NOT EXISTS arriendos (
  id TEXT PRIMARY KEY, tipo TEXT, cantidad REAL, zona TEXT, partida TEXT, proveedor TEXT, tarifa_diaria REAL,
  fecha_inicio TEXT, estado TEXT);

CREATE TABLE IF NOT EXISTS autorizaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, tipo TEXT, nivel TEXT, titulo TEXT, detalle TEXT, payload TEXT,
  estado TEXT, solicitado_por TEXT, aprobador_rol TEXT, resuelto_por TEXT, resuelto_en TEXT);

CREATE TABLE IF NOT EXISTS alertas (
  id INTEGER PRIMARY KEY AUTOINCREMENT, fecha TEXT, severidad TEXT, tipo TEXT, detalle TEXT, accion TEXT,
  entidad TEXT, estado TEXT DEFAULT 'abierta', clave TEXT UNIQUE, origen TEXT, costo REAL DEFAULT 0, evidencia TEXT);

CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts_real TEXT, ts_sim TEXT, tipo TEXT, herramienta TEXT, entrada TEXT,
  salida TEXT, ids TEXT, justificacion TEXT, actor TEXT, sesion TEXT, hash_prev TEXT, hash TEXT);

CREATE TABLE IF NOT EXISTS conversacion (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, usuario TEXT, rol TEXT, texto TEXT, sesion TEXT);

CREATE TABLE IF NOT EXISTS camaras (
  id TEXT PRIMARY KEY, nombre TEXT, zona TEXT, url TEXT, es_simulada INTEGER);

CREATE TABLE IF NOT EXISTS camara_puntos (
  id TEXT, camara_id TEXT, nombre TEXT, x REAL, y REAL, w REAL, h REAL, tipo TEXT, referencia TEXT, demo_ultimo_mov TEXT,
  demo_patron TEXT, PRIMARY KEY (camara_id, id));

CREATE TABLE IF NOT EXISTS camara_fotos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, camara_id TEXT, fecha TEXT, ruta TEXT, origen TEXT, UNIQUE (camara_id, fecha));

CREATE TABLE IF NOT EXISTS fotos_nube (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ruta_local TEXT UNIQUE, clave TEXT, tipo TEXT, fecha TEXT, ref TEXT,
  estado TEXT, intentos INTEGER DEFAULT 0, sha256 TEXT, subida_en TEXT, error TEXT);

CREATE TABLE IF NOT EXISTS uso_ia (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, fecha TEXT, origen TEXT, ref TEXT, modelo TEXT,
  tokens_entrada INTEGER, tokens_salida INTEGER, fotos INTEGER DEFAULT 0, costo_usd REAL);
CREATE TABLE IF NOT EXISTS camara_cambios (
  camara_id TEXT, punto_id TEXT, fecha TEXT, cambio REAL, PRIMARY KEY (camara_id, punto_id, fecha));
"""


def hoy_chile() -> date:
    """Fecha de hoy en America/Santiago (si falta la base de zonas horarias, la del equipo)."""
    try:
        from zoneinfo import ZoneInfo
        from datetime import datetime
        return datetime.now(ZoneInfo("America/Santiago")).date()
    except Exception:
        return date.today()


class DB:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    @contextmanager
    def tx(self):
        with self._lock:
            c = sqlite3.connect(self.ruta, timeout=30)
            c.row_factory = sqlite3.Row
            try:
                yield c
                c.commit()
            except Exception:
                c.rollback()
                raise
            finally:
                c.close()

    def inicializar(self) -> None:
        with self.tx() as c:
            c.executescript(ESQUEMA)

    # --- helpers ---
    def q(self, sql: str, params: tuple | list = ()) -> list[dict]:
        with self.tx() as c:
            return [dict(r) for r in c.execute(sql, params).fetchall()]

    def uno(self, sql: str, params: tuple | list = ()) -> dict | None:
        r = self.q(sql, params)
        return r[0] if r else None

    def ejecutar(self, sql: str, params: tuple | list = ()) -> int:
        with self.tx() as c:
            cur = c.execute(sql, params)
            return cur.lastrowid

    # --- configuración / reloj ---
    def get_config(self, clave: str, defecto=None):
        r = self.uno("SELECT valor FROM config WHERE clave=?", (clave,))
        return json.loads(r["valor"]) if r else defecto

    def set_config(self, clave: str, valor) -> None:
        self.ejecutar("INSERT INTO config(clave, valor) VALUES (?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                      (clave, json.dumps(valor, ensure_ascii=False)))

    def hoy(self) -> date:
        if self.get_config("reloj") == "real":
            return hoy_chile()
        return date.fromisoformat(self.get_config("hoy_simulado", date.today().isoformat()))

    def politica(self) -> dict:
        return self.get_config("politica", {})
