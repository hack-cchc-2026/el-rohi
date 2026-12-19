"""Anotaciones manuales: cajas, polígonos y puntos (centros de objetos), siempre en píxeles de la imagen ORIGINAL
completa (también cuando se anota dentro de una región/recorte).

Tipos de objeto (qué representa la anotación):
- individual: un objeto (cantidad = 1).
- grupo, paquete, pallet, pila: varios objetos; `cantidad` = unidades si se conocen, o cantidad_desconocida = 1.
- cara_visible: la cara de un objeto dentro de una pila (p. ej. el canto de una tabla). Cuenta como 1 objeto.
- parcial: objeto parcialmente visible (oculto o cortado). Cuenta como 1 objeto.
- desconocido: hay objetos pero no se puede saber cuántos (no aporta al conteo exacto).
Banderas aparte: `oculto` (tapado por otro objeto), `truncado` (cortado por el borde de la imagen), oclusion_pct.
"""
from __future__ import annotations

import json

from . import catalogo as CAT
from .db import DB, ahora

TIPOS_OBJETO = ("individual", "grupo", "paquete", "pallet", "pila", "cara_visible", "parcial", "desconocido")
TIPOS_MULTIPLES = ("grupo", "paquete", "pallet", "pila")
GEOMETRIAS = ("bbox", "poligono", "punto")
CAMPOS_EDITABLES = ("clase_id", "tipo_objeto", "geometria", "bbox", "poligono", "punto", "oculto", "truncado",
                    "oclusion_pct", "cantidad", "cantidad_desconocida", "instancia", "notas")


class ErrorAnotacion(ValueError):
    pass


def _num(x) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ErrorAnotacion("Las coordenadas deben ser números")
    return float(x)


def validar(a: dict, ancho: int, alto: int) -> dict:
    """Normaliza y valida una anotación. Devuelve el dict listo para guardar (geometrías como JSON)."""
    clase = CAT.buscar(a.get("clase_id"))
    if not clase:
        raise ErrorAnotacion(f"Clase desconocida: {a.get('clase_id')!r}")
    tipo = a.get("tipo_objeto") or "individual"
    if tipo not in TIPOS_OBJETO:
        raise ErrorAnotacion(f"Tipo de objeto inválido: {tipo}")
    geo = a.get("geometria")
    if geo not in GEOMETRIAS:
        raise ErrorAnotacion("geometria debe ser bbox, poligono o punto")
    out = {"clase_id": clase["id"], "tipo_objeto": tipo, "geometria": geo, "bbox": None, "poligono": None, "punto": None}
    if geo == "bbox":
        b = a.get("bbox")
        if not isinstance(b, (list, tuple)) or len(b) != 4:
            raise ErrorAnotacion("bbox debe ser [x1, y1, x2, y2]")
        x1, y1, x2, y2 = map(_num, b)
        x1, x2 = sorted((x1, x2)); y1, y2 = sorted((y1, y2))
        if x2 - x1 < 1 or y2 - y1 < 1:
            raise ErrorAnotacion("La caja es demasiado pequeña (mínimo 1 px)")
        if x1 < 0 or y1 < 0 or x2 > ancho or y2 > alto:
            raise ErrorAnotacion(f"La caja sale de la imagen ({ancho}×{alto})")
        out["bbox"] = [round(v, 2) for v in (x1, y1, x2, y2)]
    elif geo == "poligono":
        p = a.get("poligono")
        if not isinstance(p, (list, tuple)) or len(p) < 3:
            raise ErrorAnotacion("El polígono necesita al menos 3 puntos [[x, y], …]")
        pts = []
        for q in p:
            if not isinstance(q, (list, tuple)) or len(q) != 2:
                raise ErrorAnotacion("Cada punto del polígono es [x, y]")
            x, y = map(_num, q)
            if not (0 <= x <= ancho and 0 <= y <= alto):
                raise ErrorAnotacion(f"El polígono sale de la imagen ({ancho}×{alto})")
            pts.append([round(x, 2), round(y, 2)])
        if area_poligono(pts) < 1:
            raise ErrorAnotacion("El polígono no tiene área (puntos alineados o repetidos)")
        out["poligono"] = pts
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        out["bbox"] = [min(xs), min(ys), max(xs), max(ys)]       # caja envolvente, útil para COCO/YOLO
    else:
        q = a.get("punto")
        if not isinstance(q, (list, tuple)) or len(q) != 2:
            raise ErrorAnotacion("punto debe ser [x, y]")
        x, y = map(_num, q)
        if not (0 <= x <= ancho and 0 <= y <= alto):
            raise ErrorAnotacion("El punto sale de la imagen")
        out["punto"] = [round(x, 2), round(y, 2)]
    out["oculto"] = 1 if a.get("oculto") else 0
    out["truncado"] = 1 if a.get("truncado") else 0
    oc = a.get("oclusion_pct")
    out["oclusion_pct"] = None if oc in (None, "") else max(0.0, min(100.0, float(oc)))
    desconocida = bool(a.get("cantidad_desconocida")) or tipo == "desconocido"
    if tipo in TIPOS_MULTIPLES or tipo == "desconocido":
        cant = a.get("cantidad")
        if desconocida or cant in (None, ""):
            out["cantidad"], out["cantidad_desconocida"] = None, 1
        else:
            if int(cant) < 1:
                raise ErrorAnotacion("La cantidad de un grupo debe ser ≥ 1")
            out["cantidad"], out["cantidad_desconocida"] = int(cant), 0
    else:
        out["cantidad"], out["cantidad_desconocida"] = 1, 0
    out["instancia"] = (str(a["instancia"])[:40] if a.get("instancia") else None)
    out["notas"] = (str(a["notas"])[:500] if a.get("notas") else None)
    return out


def area_poligono(pts: list[list[float]]) -> float:
    return abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
                   for i in range(len(pts)))) / 2


def _a_fila(d: dict) -> dict:
    return {k: (json.dumps(v) if k in ("bbox", "poligono", "punto") and v is not None else v) for k, v in d.items()}


def de_fila(f: dict) -> dict:
    f = dict(f)
    for k in ("bbox", "poligono", "punto"):
        f[k] = json.loads(f[k]) if f.get(k) else None
    c = CAT.POR_ID.get(f.get("clase_id"))
    f["clase_codigo"] = c["codigo"] if c else None
    f["clase_nombre"] = c["nombre_tecnico"] if c else None
    return f


def _imagen(db: DB, iid: str) -> dict:
    img = db.uno("SELECT * FROM imagenes WHERE id=?", (iid,))
    if not img:
        raise KeyError(f"No existe la imagen {iid}")
    return img


def crear(db: DB, iid: str, datos: dict, usuario: str) -> dict:
    if not usuario:
        raise ErrorAnotacion("Indica quién anota (responsable)")
    img = _imagen(db, iid)
    v = validar(datos, img["ancho"], img["alto"])
    sesion = datos.get("sesion_id")
    t = ahora()
    fila = {"imagen_id": iid, "sesion_id": sesion, "anotador": usuario, **_a_fila(v), "eliminado": 0,
            "creado": t, "modificado": t, "modificado_por": usuario}
    aid = db.ex(f"INSERT INTO anotaciones ({', '.join(fila)}) VALUES ({', '.join('?' * len(fila))})", list(fila.values()))
    db.registrar(usuario, "anotaciones", aid, "crear", despues=v)
    if img["estado"] == "SIN_ETIQUETAR":
        db.ex("UPDATE imagenes SET estado='EN_REVISION', modificado=?, modificado_por=? WHERE id=?", (t, usuario, iid))
    return obtener(db, aid)


def obtener(db: DB, aid: int) -> dict:
    f = db.uno("SELECT * FROM anotaciones WHERE id=?", (aid,))
    if not f:
        raise KeyError(f"No existe la anotación {aid}")
    return de_fila(f)


def actualizar(db: DB, aid: int, cambios: dict, usuario: str) -> dict:
    actual = obtener(db, aid)
    img = _imagen(db, actual["imagen_id"])
    base = {k: actual.get(k) for k in CAMPOS_EDITABLES}
    base.update({k: v for k, v in cambios.items() if k in CAMPOS_EDITABLES})
    v = validar(base, img["ancho"], img["alto"])
    fila = _a_fila(v)
    db.ex(f"UPDATE anotaciones SET {', '.join(f'{k}=?' for k in fila)}, modificado=?, modificado_por=? WHERE id=?",
          [*fila.values(), ahora(), usuario, aid])
    db.registrar(usuario, "anotaciones", aid, "editar", antes={k: actual.get(k) for k in v}, despues=v)
    return obtener(db, aid)


def eliminar(db: DB, aid: int, usuario: str, restaurar: bool = False) -> dict:
    obtener(db, aid)
    db.ex("UPDATE anotaciones SET eliminado=?, modificado=?, modificado_por=? WHERE id=?",
          (0 if restaurar else 1, ahora(), usuario, aid))
    db.registrar(usuario, "anotaciones", aid, "restaurar" if restaurar else "eliminar")
    return obtener(db, aid)


def listar(db: DB, iid: str, anotador: str | None = None, sesion_id: int | None = None, incluir_eliminadas=False) -> list[dict]:
    sql, args = "SELECT * FROM anotaciones WHERE imagen_id=?", [iid]
    if not incluir_eliminadas:
        sql += " AND eliminado=0"
    if anotador:
        sql += " AND anotador=?"; args.append(anotador)
    if sesion_id:
        sql += " AND sesion_id=?"; args.append(sesion_id)
    return [de_fila(f) for f in db.q(sql + " ORDER BY id", args)]


def contar(anots: list[dict], clase_id: str | None = None, region: list[float] | None = None) -> dict:
    """Conteo humano a partir de anotaciones: suma unidades conocidas; los grupos sin cantidad quedan aparte.
    Si hay región, cuenta solo las anotaciones cuyo centro cae dentro."""
    def centro(a):
        if a["punto"]:
            return a["punto"]
        b = a["bbox"]
        return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]
    sel = [a for a in anots if (not clase_id or a["clase_id"] == clase_id)]
    if region:
        x1, y1, x2, y2 = region
        sel = [a for a in sel if x1 <= centro(a)[0] <= x2 and y1 <= centro(a)[1] <= y2]
    conocidas = sum(a["cantidad"] or 0 for a in sel if not a["cantidad_desconocida"])
    return {"anotaciones": len(sel), "unidades": conocidas,
            "grupos_sin_cantidad": sum(1 for a in sel if a["cantidad_desconocida"]),
            "ocultos": sum(1 for a in sel if a["oculto"]), "truncados": sum(1 for a in sel if a["truncado"]),
            "parciales": sum(1 for a in sel if a["tipo_objeto"] == "parcial")}
