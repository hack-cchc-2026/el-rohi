"""FAENA Dataset Studio · API local (FastAPI) en http://127.0.0.1:9100.
Laboratorio de datos: catálogo, anotación, ground truth, evaluación y exportación. Sin AWS ni IA pagada."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import catalogo as CAT
from . import config
from .main_db import get_db, reiniciar_db  # noqa: F401

config.asegurar_carpetas()


app = FastAPI(title="FAENA Dataset Studio", version=config.VERSION,
              description="Laboratorio local de datos y evaluación de precisión de FAENA AI.")
from .acceso import Acceso  # noqa: E402
app.add_middleware(Acceso)   # lo que no viene de este Mac (p. ej. por un túnel) necesita FDS_CODIGO_ACCESO


@app.get("/health")
def health():
    db = get_db()
    return {"estado": "ok", "servicio": "FAENA Dataset Studio", "version": config.VERSION,
            "imagenes": db.uno("SELECT COUNT(*) n FROM imagenes")["n"],
            "aws": False, "ia_pagada": False, "host": config.HOST, "puerto": config.PORT}


@app.get("/api/v1/classes")
def clases(familia: str | None = None, prioritaria: bool | None = None, q: str | None = None, formato: str = "json"):
    """Catálogo de clases. Filtros: familia (01–20 o nombre), prioritaria, q (busca en nombres y sinónimos).
    formato=csv devuelve CSV (UTF-8 con BOM)."""
    from fastapi.responses import Response
    salida = CAT.CLASES
    if familia:
        salida = [c for c in salida if c["familia_num"] == familia.zfill(2) or c["categoria"].lower() == familia.lower()]
    if prioritaria is not None:
        salida = [c for c in salida if c["prioritaria"] == prioritaria]
    if q:
        t = q.lower()
        salida = [c for c in salida if t in " ".join([c["nombre_tecnico"], c["nombre_comercial"], c["nombre_en"], c["codigo"],
                                                       *c["sinonimos_cl"]]).lower()]
    if formato == "csv":
        return Response(CAT.a_csv(salida) if salida else "", media_type="text/csv; charset=utf-8")
    return {"version": CAT.VERSION_CATALOGO, "total": len(salida), "familias": {k: v[1] for k, v in CAT.FAMILIAS.items()},
            "clases": salida}


@app.get("/api/v1/classes/{clase}")
def clase(clase: str):
    from fastapi import HTTPException
    c = CAT.buscar(clase)
    if not c:
        raise HTTPException(404, "No existe esa clase")
    return c


@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(config.WEB / "index.html")


from . import api_anotacion, api_predicciones  # noqa: E402

app.include_router(api_anotacion.r)
app.include_router(api_predicciones.r)


def _pagina(nombre):
    return lambda: FileResponse(config.WEB / nombre)


for ruta, archivo in {"/conteo": "conteo.html", "/comparar": "comparar.html", "/catalogo": "catalogo.html",
                      "/evaluacion": "evaluacion.html", "/calidad": "calidad.html", "/exportar": "exportar.html"}.items():
    app.add_api_route(ruta, _pagina(archivo), include_in_schema=False)


@app.get("/anotar", include_in_schema=False)
def pagina_anotar():
    return FileResponse(config.WEB / "anotar.html")


app.mount("/web", StaticFiles(directory=config.WEB), name="web")
