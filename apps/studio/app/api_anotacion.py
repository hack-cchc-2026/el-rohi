"""Endpoints de imágenes, anotaciones y sesiones de conteo."""
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import APIRouter, Body, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from . import anotaciones as AN
from . import config
from . import imagenes as IM
from . import sesiones as SE
from .main_db import get_db

r = APIRouter(prefix="/api/v1")


def _usuario(u: str | None) -> str:
    u = (u or "").strip()
    if not u:
        raise HTTPException(400, "Falta el responsable (usuario)")
    return u[:60]


# --------------------------------------------------------------------------------------------- imágenes
@r.post("/images/import")
async def importar_imagenes(archivos: list[UploadFile] = File(...), usuario: str = Form(...), empresa: str = Form(None),
                            obra: str = Form(None), zona: str = Form(None), categoria: str = Form(None),
                            grupo_escena: str = Form(None), procedencia: str = Form(None), licencia: str = Form(None)):
    """Importa una o varias fotos (multipart). Los videos se convierten en cuadros (1 por segundo, máx. 200)."""
    u = _usuario(usuario)
    db = get_db()
    meta = {"empresa": empresa, "obra": obra, "zona": zona, "categoria": categoria, "grupo_escena": grupo_escena,
            "procedencia": procedencia or "carga manual", "licencia": licencia or "propia FAENA (uso interno)"}
    res = {"importadas": [], "repetidas": [], "errores": [], "videos": []}
    for a in archivos:
        datos = await a.read()
        ext = Path(a.filename or "").suffix.lower()
        if ext in config.EXTENSIONES_VIDEO:
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as t:
                t.write(datos)
            try:
                v = IM.extraer_cuadros(db, Path(t.name), u, meta={**meta, "procedencia": f"cuadros de {a.filename}"})
                v["nombre"] = a.filename
                res["videos"].append(v)
                res["importadas"] += v["importadas"]; res["repetidas"] += v["repetidas"]
            except ValueError as e:
                res["errores"].append(f"{a.filename}: {e}")
            finally:
                Path(t.name).unlink(missing_ok=True)
            continue
        try:
            x = IM.importar_bytes(db, datos, a.filename or "imagen", u, meta)
            res["repetidas" if x["repetida"] else "importadas"].append(x["imagen"]["id"])
        except ValueError as e:
            res["errores"].append(str(e))
    return res


@r.post("/images/import-folder")
def importar_carpeta(datos: dict = Body(...)):
    """{"carpeta": "/ruta/local", "usuario": "...", "empresa": ..., "obra": ..., "recursivo": true}"""
    u = _usuario(datos.get("usuario"))
    try:
        return IM.importar_carpeta(get_db(), Path(datos.get("carpeta") or ""), u,
                                   {k: datos.get(k) for k in IM.CAMPOS_META}, bool(datos.get("recursivo", True)))
    except ValueError as e:
        raise HTTPException(400, str(e))


@r.get("/images")
def listar_imagenes(empresa: str | None = None, obra: str | None = None, categoria: str | None = None,
                    estado: str | None = None, q: str | None = None):
    sql, args = "SELECT * FROM imagenes WHERE 1=1", []
    for campo, val in (("empresa", empresa), ("obra", obra), ("categoria", categoria), ("estado", estado)):
        if val:
            sql += f" AND {campo}=?"; args.append(val)
    if q:
        sql += " AND (nombre_original LIKE ? OR id LIKE ? OR zona LIKE ?)"; args += [f"%{q}%"] * 3
    db = get_db()
    filas = db.q(sql + " ORDER BY id", args)
    n_anot = {f["imagen_id"]: f["n"] for f in db.q("SELECT imagen_id, COUNT(*) n FROM anotaciones WHERE eliminado=0 GROUP BY imagen_id")}
    for f in filas:
        f["anotaciones"] = n_anot.get(f["id"], 0)
    grupos = {k: sorted({f[k] for f in db.q(f"SELECT DISTINCT {k} FROM imagenes WHERE {k} IS NOT NULL")} - {None})
              for k in ("empresa", "obra", "categoria")}
    return {"total": len(filas), "imagenes": filas, "filtros": grupos}


def _img(iid: str) -> dict:
    f = get_db().uno("SELECT * FROM imagenes WHERE id=?", (iid,))
    if not f:
        raise HTTPException(404, "No existe esa imagen")
    return f


@r.get("/images/{iid}")
def ver_imagen(iid: str, usuario: str | None = None):
    """Con `usuario`: si esa persona tiene un conteo ciego en curso, solo ve SUS anotaciones y sesiones
    (así el segundo conteo independiente no se contamina con el primero)."""
    f = _img(iid)
    db = get_db()
    anots, ses = AN.listar(db, iid), SE.listar(db, iid)
    ciego = SE.ciego_activo(db, iid, usuario)
    if ciego:
        anots = [a for a in anots if a["anotador"] == usuario]
        ses = [s for s in ses if s["anotador"] == usuario]
    return {**f, "anotaciones": anots, "sesiones": ses, "ciego_activo": ciego}


@r.get("/images/{iid}/file")
def archivo_imagen(iid: str):
    return FileResponse(IM.ruta_original(_img(iid)))


@r.get("/images/{iid}/thumb")
def miniatura(iid: str):
    p = config.MINIATURAS / f"{_img(iid)['sha256']}.jpg"
    return FileResponse(p if p.exists() else IM.ruta_original(_img(iid)))


@r.patch("/images/{iid}")
def editar_imagen(iid: str, datos: dict = Body(...)):
    try:
        return IM.actualizar_meta(get_db(), iid, datos, _usuario(datos.get("usuario")))
    except KeyError:
        raise HTTPException(404, "No existe esa imagen")


# --------------------------------------------------------------------------------------------- anotaciones
@r.get("/images/{iid}/annotations")
def anotaciones_imagen(iid: str, anotador: str | None = None, sesion_id: int | None = None, eliminadas: bool = False):
    _img(iid)
    return AN.listar(get_db(), iid, anotador, sesion_id, eliminadas)


@r.post("/annotations")
def crear_anotacion(datos: dict = Body(...)):
    """{"imagen_id", "usuario", "clase_id", "tipo_objeto", "geometria": "bbox|poligono|punto",
        "bbox": [x1,y1,x2,y2] | "poligono": [[x,y],…] | "punto": [x,y], "oculto", "truncado", "cantidad", "sesion_id"}
    Coordenadas en píxeles de la imagen original completa."""
    try:
        return AN.crear(get_db(), datos.get("imagen_id"), datos, _usuario(datos.get("usuario")))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except AN.ErrorAnotacion as e:
        raise HTTPException(422, str(e))


@r.put("/annotations/{aid}")
def editar_anotacion(aid: int, datos: dict = Body(...)):
    try:
        return AN.actualizar(get_db(), aid, datos, _usuario(datos.get("usuario")))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except AN.ErrorAnotacion as e:
        raise HTTPException(422, str(e))


@r.delete("/annotations/{aid}")
def eliminar_anotacion(aid: int, usuario: str = Query(...)):
    try:
        return AN.eliminar(get_db(), aid, _usuario(usuario))
    except KeyError as e:
        raise HTTPException(404, str(e))


@r.post("/annotations/{aid}/restore")
def restaurar_anotacion(aid: int, datos: dict = Body(...)):
    try:
        return AN.eliminar(get_db(), aid, _usuario(datos.get("usuario")), restaurar=True)
    except KeyError as e:
        raise HTTPException(404, str(e))


@r.get("/annotation-types")
def tipos():
    return {"tipos_objeto": AN.TIPOS_OBJETO, "multiples": AN.TIPOS_MULTIPLES, "geometrias": AN.GEOMETRIAS}


# --------------------------------------------------------------------------------------------- sesiones
@r.post("/sessions")
def iniciar_sesion(datos: dict = Body(...)):
    """{"imagen_id", "usuario", "clase_id", "region": [x1,y1,x2,y2] | null, "ciego": true}"""
    try:
        return SE.iniciar(get_db(), datos.get("imagen_id"), _usuario(datos.get("usuario")), datos.get("clase_id"),
                          datos.get("region"), bool(datos.get("ciego", True)))
    except KeyError:
        raise HTTPException(404, "No existe esa imagen")
    except ValueError as e:
        raise HTTPException(422, str(e))


@r.get("/sessions/{sid}")
def ver_sesion(sid: int):
    try:
        s = SE.obtener(get_db(), sid)
    except KeyError as e:
        raise HTTPException(404, str(e))
    anots = AN.listar(get_db(), s["imagen_id"], sesion_id=sid)
    return {**s, "conteo_parcial": AN.contar(anots, s["clase_id"], s["region"])}
