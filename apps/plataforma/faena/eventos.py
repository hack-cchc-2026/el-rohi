"""
Registro de actividad del agente: memoria persistente y auditoría.
Solo se agregan eventos (nunca se editan); cada evento guarda el hash del anterior,
así cualquier modificación posterior rompe la cadena y se detecta.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from .db import DB


def _hash(prev: str, datos: dict) -> str:
    return hashlib.sha256((prev + json.dumps(datos, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def registrar(db: DB, tipo: str, herramienta: str | None = None, entrada=None, salida=None, ids=None,
              justificacion: str = "", actor: str = "agente", sesion: str = "") -> int:
    with db.tx() as c:
        ult = c.execute("SELECT hash FROM eventos ORDER BY id DESC LIMIT 1").fetchone()
        prev = ult["hash"] if ult else "GENESIS"
        reloj = c.execute("SELECT valor FROM config WHERE clave='reloj'").fetchone()
        hoy = c.execute("SELECT valor FROM config WHERE clave='hoy_simulado'").fetchone()
        if reloj and json.loads(reloj["valor"]) == "real":
            from .db import hoy_chile
            fecha_obra = hoy_chile().isoformat()
        else:
            fecha_obra = json.loads(hoy["valor"]) if hoy else ""
        datos = {
            "ts_real": datetime.now().isoformat(timespec="seconds"),
            "ts_sim": fecha_obra,
            "tipo": tipo, "herramienta": herramienta or "",
            "entrada": json.dumps(entrada, ensure_ascii=False, default=str) if entrada is not None else "",
            "salida": json.dumps(salida, ensure_ascii=False, default=str)[:6000] if salida is not None else "",
            "ids": json.dumps(ids or [], ensure_ascii=False), "justificacion": justificacion,
            "actor": actor, "sesion": sesion,
        }
        h = _hash(prev, datos)
        cur = c.execute(
            "INSERT INTO eventos (ts_real, ts_sim, tipo, herramienta, entrada, salida, ids, justificacion, actor, sesion,"
            " hash_prev, hash) VALUES (:ts_real,:ts_sim,:tipo,:herramienta,:entrada,:salida,:ids,:justificacion,:actor,"
            ":sesion,:hash_prev,:hash)", {**datos, "hash_prev": prev, "hash": h})
        return cur.lastrowid


def verificar_cadena(db: DB) -> dict:
    prev = "GENESIS"
    for e in db.q("SELECT * FROM eventos ORDER BY id"):
        datos = {k: e[k] for k in ("ts_real", "ts_sim", "tipo", "herramienta", "entrada", "salida", "ids",
                                    "justificacion", "actor", "sesion")}
        if e["hash_prev"] != prev or _hash(prev, datos) != e["hash"]:
            return {"integra": False, "evento_alterado": e["id"]}
        prev = e["hash"]
    return {"integra": True, "eventos": db.uno("SELECT COUNT(*) n FROM eventos")["n"]}
