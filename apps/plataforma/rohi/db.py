"""Base SQLite de ROHI: configuración, registro de eventos encadenado y gasto de IA."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS config (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS eventos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts_real TEXT, ts_sim TEXT, tipo TEXT, herramienta TEXT, entrada TEXT,
  salida TEXT, ids TEXT, justificacion TEXT, actor TEXT, sesion TEXT, hash_prev TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS uso_ia (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, fecha TEXT, origen TEXT, ref TEXT, modelo TEXT,
  tokens_entrada INTEGER, tokens_salida INTEGER, fotos INTEGER DEFAULT 0, costo_usd REAL);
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

