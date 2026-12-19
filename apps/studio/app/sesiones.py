"""Sesiones de anotación y conteo: una persona, una imagen, una clase y (opcional) una región.

Conteo CIEGO: mientras la sesión está en curso y es ciega, la API no entrega las predicciones de los modelos para esa
imagen a ese anotador. Si la persona decide verlas, queda registrado (predicciones_vistas = 1 y la hora), y el conteo
que cierre después ya no cuenta como ciego.
"""
from __future__ import annotations

import json

from . import catalogo as CAT
from .db import DB, ahora


def _region(region) -> list[float] | None:
    if region in (None, "", []):
        return None
    if isinstance(region, str):
        region = json.loads(region)
    x1, y1, x2, y2 = (float(v) for v in region)
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Región inválida: se espera [x1, y1, x2, y2] con x2 > x1 e y2 > y1")
    return [x1, y1, x2, y2]


def de_fila(f: dict | None) -> dict | None:
    if not f:
        return None
    f = dict(f)
    f["region"] = json.loads(f["region"]) if f.get("region") else None
    return f


def iniciar(db: DB, iid: str, anotador: str, clase_id: str, region=None, ciego: bool = True) -> dict:
    if not anotador:
        raise ValueError("Indica quién cuenta (anotador)")
    img = db.uno("SELECT * FROM imagenes WHERE id=?", (iid,))
    if not img:
        raise KeyError(iid)
    c = CAT.buscar(clase_id)
    if not c:
        raise ValueError(f"Clase desconocida: {clase_id}")
    reg = _region(region)
    if reg and (reg[0] < 0 or reg[1] < 0 or reg[2] > img["ancho"] or reg[3] > img["alto"]):
        raise ValueError(f"La región sale de la imagen ({img['ancho']}×{img['alto']})")
    abierta = db.uno("SELECT * FROM sesiones WHERE imagen_id=? AND anotador=? AND clase_id=? AND estado='EN_CURSO' "
                     "AND IFNULL(region,'')=IFNULL(?,'')", (iid, anotador, c["id"], json.dumps(reg) if reg else None))
    if abierta:
        return de_fila(abierta)
    sid = db.ex("INSERT INTO sesiones (imagen_id, anotador, clase_id, region, ciego, iniciada) VALUES (?,?,?,?,?,?)",
                (iid, anotador, c["id"], json.dumps(reg) if reg else None, 1 if ciego else 0, ahora()))
    db.registrar(anotador, "sesiones", sid, "iniciar", despues={"imagen": iid, "clase": c["codigo"], "region": reg, "ciego": ciego})
    return obtener(db, sid)


def obtener(db: DB, sid: int) -> dict:
    s = de_fila(db.uno("SELECT * FROM sesiones WHERE id=?", (sid,)))
    if not s:
        raise KeyError(f"No existe la sesión {sid}")
    return s


def marcar_predicciones_vistas(db: DB, sid: int, usuario: str) -> dict:
    s = obtener(db, sid)
    if not s["predicciones_vistas"]:
        db.ex("UPDATE sesiones SET predicciones_vistas=1, vio_predicciones_en=? WHERE id=?", (ahora(), sid))
        db.registrar(usuario, "sesiones", sid, "ver_predicciones")
    return obtener(db, sid)


def ciego_activo(db: DB, iid: str, anotador: str | None) -> bool:
    """¿Este anotador tiene una sesión ciega en curso sobre la imagen, sin haber pedido ver predicciones?"""
    if not anotador:
        return False
    return bool(db.uno("SELECT 1 FROM sesiones WHERE imagen_id=? AND anotador=? AND estado='EN_CURSO' AND ciego=1 "
                       "AND predicciones_vistas=0", (iid, anotador)))


def listar(db: DB, iid: str | None = None) -> list[dict]:
    if iid:
        return [de_fila(f) for f in db.q("SELECT * FROM sesiones WHERE imagen_id=? ORDER BY id", (iid,))]
    return [de_fila(f) for f in db.q("SELECT * FROM sesiones ORDER BY id")]
