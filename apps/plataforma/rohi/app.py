"""API y páginas de ROHI: /agente (agente del recorrido), /camara (subir el video) e /inventario."""
from __future__ import annotations

import json
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import acceso_movil, config, uso_ia
from . import agente_recorrido as AR
from . import inventario_video as INV
from .db import DB
from .recorrido import recorrido as R

WEB = config.RAIZ / "web"
db = DB(config.DB_PATH)


def _preparar_db() -> None:
    db.inicializar()
    if db.get_config("reloj") is None:
        db.set_config("entorno", "operacion")
        db.set_config("reloj", "real")


def _motor():
    """Motor de visión del inventario por video según .env (Bedrock por defecto)."""
    if config.VISION_PROVEEDOR == "bedrock":
        return R.VisionBedrock(config.BEDROCK_MODELO, config.VISION_LADO, config.BEDROCK_REGION,
                               config.AWS_ACCESS_KEY_ID, config.AWS_SECRET_ACCESS_KEY)
    if config.VISION_PROVEEDOR == "anthropic" and config.ANTHROPIC_API_KEY:
        return R.VisionAnthropic(config.VISION_MODELO, config.VISION_LADO)
    return R.VisionMock(Path(R.__file__).with_name("mock_respuestas_demo.json"))


def ok(datos, status: int = 200) -> JSONResponse:
    return JSONResponse(json.loads(json.dumps(datos, default=str, ensure_ascii=False)), status_code=status)


async def cuerpo(req: Request) -> dict:
    try:
        return await req.json()
    except Exception:
        return {}


async def camara(_):
    return FileResponse(WEB / "camara.html")


async def acceso_movil_api(req: Request):
    """Datos para el recuadro «Abrir en el celular» de /inventario. Solo para el equipo donde corre: lleva el código de acceso."""
    if not acceso_movil.es_local(req.scope):
        return ok({"error": "Solo disponible en el equipo donde corre ROHI"}, 403)
    if not config.PLATAFORMA_LAN:
        return ok({"lan": False, "puerto": config.PORT,
                   "como_activar": "Detén la plataforma y iníciala con ROHI_PLATAFORMA_LAN=1 "
                                   f"(por ejemplo: ROHI_PLATAFORMA_LAN=1 ROHI_PORT={config.PORT} python run.py)."})
    url = acceso_movil.url_camara()
    if not url:
        return ok({"lan": True, "url": None, "error": "Este equipo no tiene una IP de red local: conéctalo a la wifi."})
    return ok({"lan": True, "url": url, "codigo": config.CODIGO_ACCESO, "qr_svg": acceso_movil.qr_svg(url)})


async def agente_pagina(_):
    return FileResponse(WEB / "agente.html", headers={"Cache-Control": "no-cache"})


async def agente_subir(req: Request):
    form = await req.form()
    archivo = form.get("video")
    fecha = str(form.get("fecha") or "")
    modo = "secuencia" if form.get("modo") == "secuencia" else "agente"
    if archivo is None:
        return ok({"error": "Falta el video"}, 400)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        return ok({"error": "Falta la fecha del recorrido (AAAA-MM-DD)"}, 400)
    rid = f"AR-{uuid.uuid4().hex[:8]}"
    carpeta = AR.CARPETA / rid
    carpeta.mkdir(parents=True, exist_ok=True)
    ext = (archivo.filename or "video.mp4").rsplit(".", 1)[-1].lower()
    ruta = carpeta / f"video.{ext if ext in ('mp4', 'mov', 'm4v', 'webm') else 'mp4'}"
    escrito = 0
    with ruta.open("wb") as destino:
        while bloque := await archivo.read(8 * 1024 * 1024):
            escrito += len(bloque)
            if escrito > 2 * 1024 ** 3:
                break
            destino.write(bloque)
    if escrito > 2 * 1024 ** 3:
        shutil.rmtree(carpeta, ignore_errors=True)
        return ok({"error": "El video pesa más de 2 GB."}, 413)
    if uso_ia.tope_alcanzado(db):
        return ok({"error": uso_ia.MENSAJE_TOPE}, 402)
    try:
        rec = AR.iniciar(db, ruta, fecha, modo=modo, rid=rid)
    except Exception as e:
        return ok({"error": f"No se pudo conectar con Bedrock: {str(e)[:200]}"}, 502)
    return ok({"id": rec.id})


async def agente_estado(req: Request):
    d = AR.cargar(req.path_params["rid"])
    return ok(d) if d else ok({"error": "No existe ese recorrido"}, 404)


async def agente_lista(_):
    return ok({"recorridos": AR.listar(), "gasto_ia": uso_ia.resumen_mes(db),
               "modelos": {"agente": AR.MODELO_AGENTE, "vision": AR.MODELO_VISION, "verificacion": AR.MODELO_VERIFICA},
               "tope_recorrido_usd": AR.MAX_USD_RECORRIDO})


async def agente_foto(req: Request):
    rid, i = req.path_params["rid"], req.path_params["i"]
    if AR.cargar(rid) is None:
        return ok({"error": "No existe"}, 404)
    ruta = AR.CARPETA / rid / "fotos" / f"{i}.jpg"
    return FileResponse(ruta, media_type="image/jpeg") if ruta.is_file() else ok({"error": "No existe"}, 404)


async def inventario_pagina(_):
    return FileResponse(WEB / "inventario.html")


async def inventario_subir(req: Request):
    # Sin visión real (modo demo) se usa INV.MotorDemo: conteos de ejemplo, rotulados y sin costo.
    form = await req.form()
    archivo = form.get("video")
    if archivo is None:
        return ok({"error": "Falta el archivo 'video'"}, 400)
    iid = f"INV-{uuid.uuid4().hex[:8]}"
    carpeta = INV.CARPETA / iid
    carpeta.mkdir(parents=True, exist_ok=True)
    ext = (archivo.filename or "video.mp4").rsplit(".", 1)[-1].lower()
    ruta = carpeta / f"video.{ext if ext in ('mp4', 'mov', 'avi', 'mkv', 'm4v', 'webm') else 'mp4'}"
    with ruta.open("wb") as destino:      # se copia por partes: un video largo no se carga entero en memoria
        escrito = 0
        while bloque := await archivo.read(8 * 1024 * 1024):
            escrito += len(bloque)
            if escrito > 2 * 1024 ** 3:
                break
            destino.write(bloque)
    if escrito > 2 * 1024 ** 3:
        shutil.rmtree(carpeta, ignore_errors=True)
        return ok({"error": "El video pesa más de 2 GB. Grábalo en menor resolución (1080p basta)."}, 413)
    try:
        motor = _motor() if config.vision_real() else INV.MotorDemo(iid)
        inv = await run_in_threadpool(INV.analizar, db, motor, ruta, str(form.get("nombre") or "").strip()[:60], iid)
    except (ValueError, SystemExit) as e:
        return ok({"error": str(e)}, 400)
    except Exception as e:
        return ok({"error": f"Falló el análisis: {str(e)[:300]}"}, 502)
    if form.get("base") == "1" or INV.base_actual() is None:
        inv = INV.marcar_base(iid)          # el primer video queda como base automáticamente
    return ok(INV.con_comparacion(inv))


async def inventario_lista(_):
    base = INV.base_actual()
    return ok({"inventarios": INV.listar(), "base": base["id"] if base else None, "vision": config.etiqueta_vision(),
               "vision_real": config.vision_real(), "duracion_max": INV.DURACION_MAX_SEG, "max_fotos": INV.MAX_FOTOS_VIDEO, "gasto_ia": uso_ia.resumen_mes(db)})


async def inventario_ver(req: Request):
    try:
        inv = INV.cargar(req.path_params["iid"])
    except ValueError as e:
        return ok({"error": str(e)}, 400)
    if not inv:
        return ok({"error": "No existe ese inventario"}, 404)
    return ok(INV.con_comparacion(inv))


async def inventario_base(req: Request):
    try:
        return ok(INV.con_comparacion(INV.marcar_base(req.path_params["iid"])))
    except ValueError as e:
        return ok({"error": str(e)}, 400)


async def inventario_renombrar(req: Request):
    try:
        datos = await req.json()
        return ok(INV.con_comparacion(INV.renombrar(req.path_params["iid"], str(datos.get("nombre") or ""))))
    except ValueError as e:
        return ok({"error": str(e)}, 400)


async def inventario_eliminar(req: Request):
    try:
        if not INV.cargar(req.path_params["iid"]):
            return ok({"error": "No existe ese inventario"}, 404)
        return ok({"ok": True, "papelera": INV.eliminar(req.path_params["iid"])})
    except ValueError as e:
        return ok({"error": str(e)}, 400)


async def inventario_eliminar_todos(req: Request):
    try:
        datos = await req.json()
    except Exception:
        datos = {}
    if datos.get("confirmar") is not True:
        return ok({"error": "Falta confirmar: envía {\"confirmar\": true}"}, 400)
    return ok({"ok": True, "borrados": INV.eliminar_todos()})


async def inventario_reanalizar(req: Request):
    if not config.vision_real():
        return ok({"error": "Reanalizar necesita visión real (ROHI_VISION_PROVEEDOR=bedrock en .env)."}, 400)
    iid = req.path_params["iid"]
    try:
        actual = INV.cargar(iid)
        video = INV.video_de(iid)
    except ValueError as e:
        return ok({"error": str(e)}, 400)
    if not actual or not video:
        return ok({"error": "No está guardado el video de ese inventario"}, 404)
    try:
        inv = await run_in_threadpool(INV.analizar, db, _motor(), video, actual.get("nombre") or iid, iid)
    except (ValueError, SystemExit) as e:
        return ok({"error": str(e)}, 400)
    except Exception as e:
        return ok({"error": f"Falló el análisis: {str(e)[:300]}"}, 502)
    if actual.get("es_base"):
        inv = INV.marcar_base(iid)
    return ok(INV.con_comparacion(inv))


async def inventario_csv(req: Request):
    try:
        inv = INV.cargar(req.path_params["iid"])
    except ValueError as e:
        return ok({"error": str(e)}, 400)
    if not inv:
        return ok({"error": "No existe ese inventario"}, 404)
    nombre = re.sub(r"[^A-Za-z0-9 ._-]+", "_", inv.get("nombre") or inv["id"]).strip(" ._") or inv["id"]
    return Response(INV.a_csv(inv), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nombre[:80]}.csv"'})


async def inventario_papelera(_):
    return ok({"papelera": INV.listar_papelera()})


async def inventario_restaurar(req: Request):
    try:
        return ok(INV.con_comparacion(INV.restaurar(req.path_params["pid"])))
    except ValueError as e:
        return ok({"error": str(e)}, 400)


@asynccontextmanager
async def ciclo_vida(_app):
    _preparar_db()
    yield


rutas = [
    Route("/", inventario_pagina), Route("/inventario", inventario_pagina), Route("/camara", camara),
    Route("/api/acceso-movil", acceso_movil_api),
    Route("/agente", agente_pagina), Route("/api/agente", agente_lista),
    Route("/api/agente/recorrido", agente_subir, methods=["POST"]),
    Route("/api/agente/recorrido/{rid}", agente_estado), Route("/api/agente/recorrido/{rid}/foto/{i:int}", agente_foto),
    Route("/api/inventario", inventario_lista), Route("/api/inventario/video", inventario_subir, methods=["POST"]),
    Route("/api/inventario/borrar-todo", inventario_eliminar_todos, methods=["POST"]),
    Route("/api/inventario-papelera", inventario_papelera),
    Route("/api/inventario-papelera/{pid}/restaurar", inventario_restaurar, methods=["POST"]),
    Route("/api/inventario/{iid}", inventario_ver), Route("/api/inventario/{iid}/base", inventario_base, methods=["POST"]),
    Route("/api/inventario/{iid}", inventario_eliminar, methods=["DELETE"]),
    Route("/api/inventario/{iid}/renombrar", inventario_renombrar, methods=["POST"]),
    Route("/api/inventario/{iid}/reanalizar", inventario_reanalizar, methods=["POST"]),
    Route("/api/inventario/{iid}/csv", inventario_csv),
    Mount("/web", StaticFiles(directory=WEB), name="web"),
]
INV.CARPETA.mkdir(parents=True, exist_ok=True)
rutas.append(Mount("/inventarios", StaticFiles(directory=INV.CARPETA), name="inventarios"))

app = Starlette(routes=rutas, lifespan=ciclo_vida)
app.add_middleware(acceso_movil.AccesoMovil)   # no hace nada salvo ROHI_PLATAFORMA_LAN=1
