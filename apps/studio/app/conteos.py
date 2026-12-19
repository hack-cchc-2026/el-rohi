"""Conteos humanos (ground truth de cantidad) y revisión.

Reglas (no negociables):
- Un conteo solo lo registra una PERSONA. `origen` es 'humano' o 'importado' (planilla humana); nunca 'modelo'.
  No existe ruta para convertir una predicción en conteo.
- El conteo es ciego si la sesión era ciega y la persona NO pidió ver predicciones antes de registrarlo.
- Estados de imagen: SIN_ETIQUETAR → EN_REVISION (anotación iniciada) → ETIQUETADO (hay conteo registrado)
  → VALIDADO / RECHAZADO / REQUIERE_SEGUNDA_REVISION (decide un revisor DISTINTO del anotador).
- VALIDADO exige al menos un conteo humano de esa imagen. Si hay dos conteos independientes de la misma clase y región
  que no coinciden, la imagen queda en REQUIERE_SEGUNDA_REVISION y no se puede validar hasta resolverlo.
"""
from __future__ import annotations

import json

from . import anotaciones as AN
from . import catalogo as CAT
from . import sesiones as SE
from .db import DB, ahora

ESTADOS_REVISION = ("VALIDADO", "RECHAZADO", "REQUIERE_SEGUNDA_REVISION")
ESTADOS = ("SIN_ETIQUETAR", "EN_REVISION", "ETIQUETADO") + ESTADOS_REVISION


def _ent(v, nombre):
    if v in (None, ""):
        return None
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"{nombre} debe ser un número entero")
    if v < 0:
        raise ValueError(f"{nombre} no puede ser negativo")
    return v


def de_fila(f):
    if not f:
        return None
    f = dict(f)
    f["region"] = json.loads(f["region"]) if f.get("region") else None
    c = CAT.POR_ID.get(f["clase_id"])
    f["clase_codigo"] = c["codigo"] if c else None
    return f


def registrar(db: DB, sesion_id: int, usuario: str, datos: dict) -> dict:
    """Cierra la sesión y registra el conteo humano. `cantidad_visible_confirmada` es obligatoria (puede ser 0)."""
    s = SE.obtener(db, sesion_id)
    if s["estado"] != "EN_CURSO":
        raise ValueError("Esta sesión de conteo ya está cerrada")
    if usuario != s["anotador"]:
        raise ValueError(f"La sesión pertenece a {s['anotador']}: solo esa persona puede registrar su conteo")
    visible = _ent(datos.get("cantidad_visible_confirmada"), "La cantidad visible")
    if visible is None:
        raise ValueError("Falta la cantidad visible confirmada (escribe 0 si no hay ninguno)")
    fisica = _ent(datos.get("cantidad_fisica_confirmada"), "La cantidad física")
    ocultos = _ent(datos.get("objetos_ocultos"), "Los objetos ocultos")
    estimada = _ent(datos.get("cantidad_estimada"), "La cantidad estimada")
    ocl = datos.get("oclusion_pct")
    ocl = None if ocl in (None, "") else float(ocl)
    if ocl is not None and not 0 <= ocl <= 100:
        raise ValueError("La oclusión debe estar entre 0 y 100 %")
    ciego = 1 if (s["ciego"] and not s["predicciones_vistas"]) else 0
    anots = AN.listar(db, s["imagen_id"], sesion_id=sesion_id)
    marcado = AN.contar(anots, s["clase_id"], s["region"])
    t = ahora()
    cid = db.ex("INSERT INTO conteos (imagen_id, sesion_id, clase_id, region, cantidad_fisica_confirmada, cantidad_visible_confirmada, "
                "cantidad_estimada, objetos_ocultos, oclusion_pct, anotador, ciego, origen, estado, notas, creado, modificado, modificado_por) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,'humano','ETIQUETADO',?,?,?,?)",
                (s["imagen_id"], sesion_id, s["clase_id"], json.dumps(s["region"]) if s["region"] else None, fisica, visible, estimada,
                 ocultos, ocl, usuario, ciego, datos.get("notas"), t, t, usuario))
    db.ex("UPDATE sesiones SET estado='CERRADA', cerrada=? WHERE id=?", (t, sesion_id))
    # metadatos de captura que la persona confirma al contar
    meta = {k: datos[k] for k in ("calidad_imagen", "angulo", "distancia_m", "iluminacion") if datos.get(k) not in (None, "")}
    if meta:
        db.ex("UPDATE imagenes SET " + ", ".join(f"{k}=?" for k in meta) + " WHERE id=?", (*meta.values(), s["imagen_id"]))
    db.registrar(usuario, "conteos", cid, "registrar", despues={"visible": visible, "fisica": fisica, "ocultos": ocultos,
                                                                 "ciego": bool(ciego), "marcas_en_sesion": marcado})
    _recalcular_estado(db, s["imagen_id"], usuario)
    return {"conteo": obtener(db, cid), "marcas_en_sesion": marcado,
            "aviso": None if marcado["unidades"] == visible else
            f"Marcaste {marcado['unidades']} unidades en la foto pero registraste {visible}. Ambos datos quedan guardados."}


def obtener(db: DB, cid: int) -> dict:
    c = de_fila(db.uno("SELECT * FROM conteos WHERE id=?", (cid,)))
    if not c:
        raise KeyError(f"No existe el conteo {cid}")
    return c


def listar(db: DB, imagen_id: str | None = None) -> list[dict]:
    if imagen_id:
        return [de_fila(f) for f in db.q("SELECT * FROM conteos WHERE imagen_id=? ORDER BY id", (imagen_id,))]
    return [de_fila(f) for f in db.q("SELECT * FROM conteos ORDER BY id")]


def discrepancias(db: DB, imagen_id: str) -> list[dict]:
    """Conteos independientes (personas distintas) de la misma clase y región que no coinciden."""
    grupos: dict[tuple, list[dict]] = {}
    for c in listar(db, imagen_id):
        if c["estado"] == "RECHAZADO":
            continue
        grupos.setdefault((c["clase_id"], json.dumps(c["region"])), []).append(c)
    out = []
    for (clase, reg), cs in grupos.items():
        personas = {c["anotador"] for c in cs}
        valores = sorted({c["cantidad_visible_confirmada"] for c in cs})
        if len(personas) >= 2:
            out.append({"clase_id": clase, "clase_codigo": cs[0]["clase_codigo"], "region": json.loads(reg),
                        "conteos": [{"id": c["id"], "anotador": c["anotador"], "visible": c["cantidad_visible_confirmada"],
                                     "ciego": bool(c["ciego"])} for c in cs],
                        "coinciden": len(valores) == 1, "diferencia_max": valores[-1] - valores[0]})
    return out


def _recalcular_estado(db: DB, imagen_id: str, usuario: str):
    img = db.uno("SELECT estado FROM imagenes WHERE id=?", (imagen_id,))
    nuevo = img["estado"]
    if any(not d["coinciden"] for d in discrepancias(db, imagen_id)):
        nuevo = "REQUIERE_SEGUNDA_REVISION"
    elif img["estado"] in ("SIN_ETIQUETAR", "EN_REVISION"):
        nuevo = "ETIQUETADO"
    if nuevo != img["estado"]:
        db.ex("UPDATE imagenes SET estado=?, modificado=?, modificado_por=? WHERE id=?", (nuevo, ahora(), usuario, imagen_id))
        db.registrar(usuario, "imagenes", imagen_id, "estado", antes={"estado": img["estado"]}, despues={"estado": nuevo})


def revisar(db: DB, imagen_id: str, revisor: str, estado: str, notas: str | None = None) -> dict:
    """Decisión de un revisor humano sobre la imagen. Nunca la toma el sistema por su cuenta."""
    if estado not in ESTADOS_REVISION:
        raise ValueError(f"Estado de revisión inválido. Opciones: {', '.join(ESTADOS_REVISION)}")
    if not revisor:
        raise ValueError("Falta el revisor")
    img = db.uno("SELECT * FROM imagenes WHERE id=?", (imagen_id,))
    if not img:
        raise KeyError(imagen_id)
    cs = [c for c in listar(db, imagen_id) if c["origen"] in ("humano", "importado")]
    if estado == "VALIDADO":
        if not cs:
            raise ValueError("No se puede validar: la imagen no tiene ningún conteo humano. Las predicciones de modelos no sirven como referencia.")
        if any(c["anotador"] == revisor for c in cs):
            raise ValueError("La persona que contó no puede validar su propio conteo: debe hacerlo otro revisor")
        if any(not d["coinciden"] for d in discrepancias(db, imagen_id)):
            raise ValueError("Hay conteos independientes que no coinciden: resuelve la discrepancia (rechaza el conteo erróneo o haz un tercero)")
    db.ex("UPDATE imagenes SET estado=?, modificado=?, modificado_por=? WHERE id=?", (estado, ahora(), revisor, imagen_id))
    if estado == "VALIDADO":
        db.ex("UPDATE conteos SET estado='VALIDADO', revisor=?, modificado=?, modificado_por=? WHERE imagen_id=? AND estado!='RECHAZADO'",
              (revisor, ahora(), revisor, imagen_id))
    db.registrar(revisor, "imagenes", imagen_id, "revisar", antes={"estado": img["estado"]}, despues={"estado": estado, "notas": notas})
    return dict(db.uno("SELECT * FROM imagenes WHERE id=?", (imagen_id,)))


def rechazar_conteo(db: DB, conteo_id: int, revisor: str, motivo: str) -> dict:
    c = obtener(db, conteo_id)
    if not motivo:
        raise ValueError("Indica el motivo del rechazo")
    db.ex("UPDATE conteos SET estado='RECHAZADO', revisor=?, notas=?, modificado=?, modificado_por=? WHERE id=?",
          (revisor, ((c.get("notas") or "") + f" | Rechazado: {motivo}").strip(" |"), ahora(), revisor, conteo_id))
    db.registrar(revisor, "conteos", conteo_id, "rechazar", despues={"motivo": motivo})
    img = db.uno("SELECT estado FROM imagenes WHERE id=?", (c["imagen_id"],))
    if img["estado"] == "REQUIERE_SEGUNDA_REVISION" and all(d["coinciden"] for d in discrepancias(db, c["imagen_id"])):
        db.ex("UPDATE imagenes SET estado='ETIQUETADO' WHERE id=?", (c["imagen_id"],))
        db.registrar(revisor, "imagenes", c["imagen_id"], "estado", antes={"estado": img["estado"]}, despues={"estado": "ETIQUETADO"})
    return obtener(db, conteo_id)
