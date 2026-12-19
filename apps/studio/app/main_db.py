"""Conexión única a la base (se reabre en los tests con reiniciar_db)."""
from __future__ import annotations

from . import config
from .db import DB

_db: DB | None = None


def get_db() -> DB:
    global _db
    if _db is None:
        _db = DB(config.DB_PATH)
    return _db


def reiniciar_db() -> None:
    global _db
    _db = None
