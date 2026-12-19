"""Endpoints de predicciones importadas, conteos humanos, revisión y comparación."""
from __future__ import annotations

from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile

from . import comparacion as CMP
from . import conteos as CO
from . import predicciones as PR
from . import sesiones as SE
from .api_anotacion import _img, _usuario
from .main_db import get_db

r = APIRouter(prefix="/api/v1")

AVISO_CIEGO = ("Tienes un conteo ciego en curso en esta imagen: las predicciones de los modelos y los conteos de otras "
               "personas están ocultos. Registra tu conteo primero, o pide verlas (quedará registrado y tu conteo dejará de ser ciego).")


# --------------------------------------------------------------------------------------------- predicciones
@r.post("/predictions/import")
async def importar_predicciones(archivo: UploadFile = File(...), imagen_id: str = Form(...), modelo: str = Form(...),
                                version: str = Form(...), usuario: str = Form(...), formato: str = Form(None),
                                region: str = Form(None), clase_por_defecto: str = Form(None), notas: str = Form(None)):
    """Importa un archivo JSON de resultados de un modelo (Nova, DINO, SAM, YOLO-JSON) para una imagen.
    `region` "x1,y1,x2,y2" es obligatoria para máscaras relativas a un recorte (SAM). No ejecuta ningún modelo."""
    _img(imagen_id)
    try:
        return PR.importar(get_db(), await archivo.read(), archivo.filename or "predicciones.json", imagen_id, modelo, version,
                           _usuario(usuario), formato, region, clase_por_defecto, notas)
    except (ValueError, KeyError) as e:
        raise HTTPException(422, f"No se pudo importar: {e}")


@r.get("/images/{iid}/predictions")
def ver_predicciones(iid: str, usuario: str | None = None, ver: bool = False, lote: str | None = None):
    _img(iid)
    db = get_db()
    if SE.ciego_activo(db, iid, usuario):
        if not ver:
            return {"ocultas": True, "mensaje": AVISO_CIEGO, "lotes": [], "predicciones": []}
        for s in SE.listar(db, iid):
            if s["anotador"] == usuario and s["estado"] == "EN_CURSO":
                SE.marcar_predicciones_vistas(db, s["id"], usuario)
    return {"ocultas": False, "lotes": PR.lotes(db, iid), "predicciones": PR.listar(db, iid, lote)}


@r.get("/predictions/batches")
def todos_los_lotes():
    return PR.lotes(get_db())


# --------------------------------------------------------------------------------------------- conteos
@r.post("/counts")
def registrar_conteo(datos: dict = Body(...)):
    """{"sesion_id", "usuario", "cantidad_visible_confirmada", "cantidad_fisica_confirmada"?, "objetos_ocultos"?,
        "cantidad_estimada"?, "oclusion_pct"?, "calidad_imagen"?, "angulo"?, "distancia_m"?, "iluminacion"?, "notas"?}"""
    try:
        return CO.registrar(get_db(), int(datos.get("sesion_id") or 0), _usuario(datos.get("usuario")), datos)
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


@r.get("/images/{iid}/counts")
def conteos_imagen(iid: str, usuario: str | None = None):
    _img(iid)
    db = get_db()
    if SE.ciego_activo(db, iid, usuario):
        return {"ocultos": True, "mensaje": AVISO_CIEGO,
                "conteos": [c for c in CO.listar(db, iid) if c["anotador"] == usuario], "discrepancias": []}
    return {"ocultos": False, "conteos": CO.listar(db, iid), "discrepancias": CO.discrepancias(db, iid)}


@r.post("/images/{iid}/review")
def revisar_imagen(iid: str, datos: dict = Body(...)):
    """{"revisor", "estado": "VALIDADO|RECHAZADO|REQUIERE_SEGUNDA_REVISION", "notas"?}. Solo personas."""
    _img(iid)
    try:
        return CO.revisar(get_db(), iid, _usuario(datos.get("revisor")), datos.get("estado"), datos.get("notas"))
    except ValueError as e:
        raise HTTPException(422, str(e))


@r.post("/counts/{cid}/reject")
def rechazar_conteo(cid: int, datos: dict = Body(...)):
    try:
        return CO.rechazar_conteo(get_db(), cid, _usuario(datos.get("revisor")), datos.get("motivo"))
    except KeyError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


# --------------------------------------------------------------------------------------------- comparación
@r.get("/images/{iid}/compare")
def comparar(iid: str, lote: str, usuario: str | None = None, conteo: int | None = None, umbral_iou: float = 0.5):
    _img(iid)
    db = get_db()
    if SE.ciego_activo(db, iid, usuario):
        raise HTTPException(409, AVISO_CIEGO)
    try:
        return CMP.comparar(db, iid, lote, conteo, umbral_iou)
    except KeyError as e:
        raise HTTPException(404, str(e))


@r.get("/counts")
def todos_los_conteos(usuario: str | None = None):
    """Conteos de todas las imágenes, con discrepancias. Oculta los de otras personas en imágenes donde `usuario`
    tiene un conteo ciego en curso."""
    db = get_db()
    salida = []
    for img in db.q("SELECT id, nombre_original, estado, ancho, alto FROM imagenes WHERE id IN (SELECT imagen_id FROM conteos) "
                    "OR id IN (SELECT imagen_id FROM sesiones) ORDER BY id"):
        ciego = SE.ciego_activo(db, img["id"], usuario)
        cs = CO.listar(db, img["id"])
        salida.append({**img, "ciego_activo": ciego,
                       "conteos": [c for c in cs if not ciego or c["anotador"] == usuario],
                       "discrepancias": [] if ciego else CO.discrepancias(db, img["id"]),
                       "sesiones_abiertas": [s for s in SE.listar(db, img["id"]) if s["estado"] == "EN_CURSO"
                                             and (not ciego or s["anotador"] == usuario)]})
    return salida
