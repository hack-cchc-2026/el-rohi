"""API web de FAENA AI (Starlette, el mismo motor sobre el que corre FastAPI)."""
from __future__ import annotations

import json
import re
import shutil
import uuid
from contextlib import asynccontextmanager

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import config
from . import dominio as D
from . import semilla
from . import canales
from .agente import procesar_mensaje
from .db import DB
from .eventos import verificar_cadena
from .herramientas import ErrorHerramienta, oc_pendientes, resolver_decision, stock_fisico, stock_reservado
from .monitor import MonitorEnSegundoPlano, avanzar_reloj, ejecutar_monitor, proveedor_posterga
from . import nube, uso_ia
from .recorrido_svc import CARPETA, SESIONES_VIVO, SesionVivo, analizar_video, zonas_obra, _motor
from . import inventario_video as INV
from . import acceso_movil
from . import agente_recorrido as AR

WEB = config.RAIZ / "web"
db = DB(config.DB_PATH)


def _preparar_db() -> None:
    # Una base creada antes de separar operación y demo trae datos de ejemplo: se aparta (no se borra).
    if not config.ES_DEMO and config.DB_PATH.exists() and db.get_config("entorno") != "operacion":
        destino = config.DB_PATH.with_name("faena_demo_antigua.db")
        if destino.exists():
            destino.unlink()
        config.DB_PATH.rename(destino)
    if not config.DB_PATH.exists():
        semilla.cargar(db, entorno=config.ENTORNO)
        ejecutar_monitor(db)
    else:
        db.inicializar()
    CARPETA.mkdir(parents=True, exist_ok=True)
    canales.sincronizar_contactos(db)


# ------------------------------------------------------------------------------------------ helpers
def ok(datos, status: int = 200) -> JSONResponse:
    return JSONResponse(json.loads(json.dumps(datos, default=str, ensure_ascii=False)), status_code=status)


async def cuerpo(req: Request) -> dict:
    try:
        return await req.json()
    except Exception:
        return {}


# ------------------------------------------------------------------------------------------ páginas
async def inicio(_):
    return FileResponse(WEB / "index.html")


async def captura(_):
    return FileResponse(WEB / "captura.html")


async def camara(_):
    return FileResponse(WEB / "camara.html")


async def acceso_movil_api(req: Request):
    """Datos para el recuadro «Abrir en el iPhone» de /inventario. Solo para este Mac: lleva el código de acceso."""
    if not acceso_movil.es_local(req.scope):
        return ok({"error": "Solo disponible en el Mac donde corre FAENA"}, 403)
    if not config.PLATAFORMA_LAN:
        return ok({"lan": False, "puerto": config.PORT,
                   "como_activar": "Detén la plataforma y iníciala con FAENA_PLATAFORMA_LAN=1 "
                                   f"(por ejemplo: FAENA_PLATAFORMA_LAN=1 FAENA_PORT={config.PORT} python run.py --demo)."})
    url = acceso_movil.url_camara()
    if not url:
        return ok({"lan": True, "url": None, "error": "Este Mac no tiene una IP de red local: conéctalo a la wifi."})
    return ok({"lan": True, "url": url, "codigo": config.CODIGO_ACCESO, "qr_svg": acceso_movil.qr_svg(url)})


# ------------------------------------------------------------------------------------------ API
def _texto_nube(n: dict) -> str:
    if not n["configurada"]:
        return "Respaldo de fotos en AWS S3: apagado (faltan el bucket y las claves en .env)"
    txt = f"{n['subidas']} fotos respaldadas en S3 ({n['bucket']})"
    if n["pendientes"]:
        txt += f" · {n['pendientes']} por subir" + (f", {n['con_error']} con error (se reintenta)" if n["con_error"] else "")
    return txt


async def estado(_):
    hoy = db.hoy()
    alertas = db.q("SELECT severidad, COUNT(*) n FROM alertas WHERE estado='abierta' GROUP BY severidad")
    automaticas = db.uno("SELECT COUNT(*) n FROM autorizaciones WHERE estado='aprobada_por_politica'")["n"]
    reservas = db.uno("SELECT COUNT(*) n FROM reservas WHERE linea_id IS NOT NULL")["n"]
    duplicados = db.uno("SELECT COUNT(*) n FROM eventos WHERE herramienta='detect_duplicate_requests' AND salida LIKE '%\"DUPLICADO\"%'")["n"]
    humanas = db.uno("SELECT COUNT(*) n FROM autorizaciones WHERE nivel='humano'")["n"]
    gestiones = automaticas + reservas + duplicados + db.uno("SELECT COUNT(*) n FROM alertas")["n"]
    return ok({
        "modo": config.etiqueta_modo(), "es_demo": not config.modo_ia_activo(),
        "vision": config.etiqueta_vision(),
        "hoy": hoy.isoformat(), "hoy_cl": D.fecha_cl(hoy), "dia_semana": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"][hoy.weekday()],
        "obra": db.get_config("obra"), "politica": db.politica(),
        "entorno": config.ENTORNO, "reloj_real": db.get_config("reloj") == "real", "usuario_panel": config.USUARIO_PANEL,
        "whatsapp": config.whatsapp_configurado(), "gasto_ia": uso_ia.resumen_mes(db), "nube": nube.estado(db),
        "solicitudes_abiertas": db.uno("SELECT COUNT(DISTINCT solicitud_id) n FROM solicitud_lineas WHERE estado NOT IN "
                                       "('consumida','entregada_a_terreno','anulada','fusionada','rechazada')")["n"],
        "alertas": {a["severidad"]: a["n"] for a in alertas},
        "decisiones_pendientes": db.uno("SELECT COUNT(*) n FROM autorizaciones WHERE estado='pendiente'")["n"],
        "plata_detectada": db.uno("SELECT COALESCE(SUM(costo),0) s FROM alertas WHERE origen='recorrido'")["s"],
        "impacto": {"gestiones_automaticas": gestiones, "decisiones_humanas": humanas, "duplicados_evitados": duplicados,
                    "minutos_ahorrados_estimados": gestiones * 15,
                    "nota": "Estimación referencial: 15 minutos de trabajo administrativo por gestión automática."},
        "monitoreando": [
            f"{db.uno('SELECT COUNT(*) n FROM ordenes_compra WHERE estado IN (?,?)', ('emitida', 'recibida_parcial'))['n']} órdenes de compra en curso",
            f"{db.uno('SELECT COUNT(*) n FROM cotizaciones WHERE estado=?', ('recibida',))['n']} cotizaciones por adjudicar",
            f"{db.uno('SELECT COUNT(*) n FROM arriendos WHERE estado=?', ('activo',))['n']} equipos arrendados",
            f"{db.uno('SELECT COUNT(*) n FROM materiales')['n']} materiales en el presupuesto de la obra",
            _texto_nube(nube.estado(db))],
    })


async def chat(req: Request):
    b = await cuerpo(req)
    texto = (b.get("texto") or "").strip()
    if not texto:
        return ok({"error": "Mensaje vacío"}, 400)
    res = await run_in_threadpool(procesar_mensaje, db, b.get("usuario") or "Juan Pérez", texto, b.get("sesion") or "web")
    return ok(res)


DESCRIPCION_TIPO = {"herramienta": "🔧", "plan": "🧠", "percepcion": "👁️", "respuesta": "💬", "monitor": "⏱️", "reloj": "📅",
                    "decision_humana": "👆", "accion": "⚡", "error": "⚠️"}


async def actividad(req: Request):
    n = int(req.query_params.get("n", 60))
    evs = db.q("SELECT id, ts_real, ts_sim, tipo, herramienta, entrada, salida, ids, justificacion, actor FROM eventos ORDER BY id DESC LIMIT ?", (n,))
    for e in evs:
        e["icono"] = DESCRIPCION_TIPO.get(e["tipo"], "•")
        e["ids"] = json.loads(e["ids"] or "[]")
        try:
            sal = json.loads(e["salida"]) if e["salida"] else {}
        except Exception:
            sal = {}
        e["error"] = sal.get("error") if isinstance(sal, dict) else None
        e.pop("salida")
    return ok(evs)


async def alertas(_):
    filas = db.q("SELECT * FROM alertas ORDER BY CASE estado WHEN 'abierta' THEN 0 ELSE 1 END, "
                 "CASE severidad WHEN 'Crítica' THEN 0 WHEN 'Alta' THEN 1 WHEN 'Media' THEN 2 ELSE 3 END, id DESC")
    for f in filas:
        f["evidencia"] = json.loads(f["evidencia"] or "[]")
    return ok(filas)


async def cerrar_alerta(req: Request):
    db.ejecutar("UPDATE alertas SET estado='resuelta' WHERE id=?", (int(req.path_params["id"]),))
    return ok({"ok": True})


async def decisiones(_):
    filas = db.q("SELECT * FROM autorizaciones ORDER BY CASE estado WHEN 'pendiente' THEN 0 ELSE 1 END, id DESC")
    for f in filas:
        f["payload"] = json.loads(f["payload"] or "{}")
    return ok(filas)


async def resolver(req: Request):
    b = await cuerpo(req)
    try:
        r = resolver_decision(db, int(req.path_params["id"]), b.get("accion", "aprobar"), b.get("usuario", "María González"))
    except ErrorHerramienta as e:
        return ok({"error": str(e)}, 400)
    return ok(r)


async def reloj(req: Request):
    if (r := _solo_demo()):
        return r
    b = await cuerpo(req)
    return ok(await run_in_threadpool(avanzar_reloj, db, int(b.get("dias", 1))))


async def monitor(_):
    return ok(await run_in_threadpool(ejecutar_monitor, db))


async def demo_postergar(req: Request):
    if (r := _solo_demo()):
        return r
    b = await cuerpo(req)
    r = proveedor_posterga(db, b.get("oc_id", "OC-0004"), int(b.get("dias_habiles", 4)))
    return ok(r)


def _solo_demo():
    return None if config.ES_DEMO else ok({"error": "Solo disponible en el modo demo (python run.py --demo)."}, 403)


async def demo_reset(_):
    if (r := _solo_demo()):
        return r
    semilla.cargar(db, entorno="demo")
    ejecutar_monitor(db)
    canales.sincronizar_contactos(db)
    return ok({"ok": True, "hoy": db.hoy().isoformat()})


async def demo_recorrido(_):
    if config.VISION_PROVEEDOR == 'vision_local':
        return ok({"error":"Carga una grabación real desde Vision. No se simularon resultados."},409)
    """Escenario F sin grabar: analiza un video sintético de ejemplo con los carteles QR de la demo."""
    if (r := _solo_demo()):
        return r
    from .recorrido.generar_video_demo import generar
    rid = f"REC-{db.hoy():%Y%m%d}-demo-{uuid.uuid4().hex[:4]}"
    ruta = CARPETA / rid / "video.mp4"
    await run_in_threadpool(generar, ruta)
    try:
        res = await run_in_threadpool(analizar_video, db, ruta, rid)
    except SystemExit as e:
        return ok({"error": str(e)}, 400)
    return ok(res)


# ------------------------------------------------------------------------------------------ WhatsApp (Twilio)
def _url_webhook(req: Request) -> str:
    """La URL exacta que llamó Twilio (necesaria para validar su firma), aunque llegue a través del túnel."""
    ruta = req.url.path + (f"?{req.url.query}" if req.url.query else "")
    if config.URL_PUBLICA:
        return config.URL_PUBLICA + ruta
    proto = req.headers.get("x-forwarded-proto", req.url.scheme)
    host = req.headers.get("x-forwarded-host") or req.headers.get("host") or req.url.netloc
    return f"{proto}://{host}{ruta}"


async def whatsapp_twilio(req: Request):
    if not config.whatsapp_configurado():
        return ok({"error": "WhatsApp no está configurado (faltan TWILIO_* en .env)"}, 503)
    params = {k: str(v) for k, v in (await req.form()).items()}
    if not canales.firma_valida(config.TWILIO_AUTH_TOKEN, _url_webhook(req), params, req.headers.get("x-twilio-signature", "")):
        return ok({"error": "Firma de Twilio inválida"}, 403)
    canales.procesar_en_segundo_plano(db, canales.WhatsAppTwilio.desde_config(), params)
    return Response('<?xml version="1.0" encoding="UTF-8"?><Response></Response>', media_type="text/xml")


async def canal_estado(_):
    contactos = db.q("SELECT nombre, rol FROM usuarios WHERE id LIKE 'WA%'")
    return ok({"whatsapp_configurado": config.whatsapp_configurado(), "contactos": contactos,
               "numero_whatsapp": config.TWILIO_WHATSAPP_FROM.removeprefix("whatsapp:") if config.whatsapp_configurado() else None})


async def canal_mensajes(req: Request):
    """Mensajes que llegaron y salieron por WhatsApp, para mostrarlos en el panel en vivo."""
    desde = int(req.query_params.get("desde", "0") or 0)
    return ok(db.q("SELECT id, ts, usuario, rol, texto FROM conversacion WHERE sesion LIKE 'wa-%' AND id > ? ORDER BY id LIMIT 50", (desde,)))


async def plata_parada_api(_):
    from . import plata_parada
    return ok(plata_parada.calcular(db))


async def camara_foto_ahora(req: Request):
    """Toma la foto de hoy de una cámara (real o simulada) y devuelve los días sin movimiento por punto."""
    from . import camaras
    cid = req.path_params["id"]
    r = await run_in_threadpool(camaras.tomar_foto, db, cid)
    if r.get("error"):
        return ok(r, 400)
    return ok(camaras.estado_camara(db, cid))


async def auditoria(_):
    return ok(verificar_cadena(db))


async def usuarios(_):
    return ok(db.q("SELECT * FROM usuarios"))


async def tabla(req: Request):
    nombre = req.path_params["nombre"]
    if nombre == "solicitudes":
        filas = db.q("SELECT s.id, s.fecha, s.solicitante, s.partida, s.estado AS estado_solicitud, s.es_simulado, l.id AS linea, l.material, "
                     "m.nombre, m.unidad, l.cantidad, l.fecha_requerida, l.estado, l.cantidad_reservada, l.cantidad_comprar, l.clasificacion, l.referencia "
                     "FROM solicitudes s LEFT JOIN solicitud_lineas l ON l.solicitud_id=s.id LEFT JOIN materiales m ON m.codigo=l.material "
                     "ORDER BY s.id DESC, l.id")
    elif nombre == "inventario":
        hoy = db.hoy()
        filas = []
        for m in db.q("SELECT codigo, nombre, unidad, categoria FROM materiales ORDER BY codigo"):
            fis, res = stock_fisico(db, m["codigo"]), stock_reservado(db, m["codigo"])
            pend = sum(o["cantidad"] - o["recibida"] for o in oc_pendientes(db, m["codigo"]))
            filas.append({**m, "fisico": fis, "reservado": res, "libre": max(0, fis - res), "en_camino": pend})
    elif nombre == "proveedores":
        obra = db.get_config("obra")
        filas = db.q("SELECT id, razon_social, rut, comuna, categorias, plazo_habitual, cumplimiento, flete_fijo, flete_km, "
                     "despacho_gratis_desde, lat, lon, es_simulado FROM proveedores")
        for f in filas:
            f["categorias"] = json.loads(f["categorias"])
            f["distancia_km"] = round(D.distancia_km(obra["lat"], obra["lon"], f["lat"], f["lon"]), 1)
            f["rut_valido"] = D.rut_valido(f["rut"])
    elif nombre == "ordenes":
        filas = db.q("SELECT o.*, p.razon_social FROM ordenes_compra o JOIN proveedores p ON p.id=o.proveedor_id ORDER BY o.id DESC")
        for f in filas:
            f["lineas"] = db.q("SELECT l.*, m.nombre FROM oc_lineas l JOIN materiales m ON m.codigo=l.material WHERE oc_id=?", (f["id"],))
    elif nombre == "arriendos":
        filas = db.q("SELECT a.*, p.estado AS estado_partida, p.fecha_termino FROM arriendos a JOIN partidas p ON p.codigo=a.partida")
    elif nombre == "cotizaciones":
        filas = db.q("SELECT c.*, p.razon_social FROM cotizaciones c JOIN proveedores p ON p.id=c.proveedor_id ORDER BY c.id DESC")
    elif nombre == "partidas":
        filas = db.q("SELECT * FROM partidas")
    else:
        return ok({"error": "tabla desconocida"}, 404)
    return ok(filas)


async def subir_recorrido(req: Request):
    if config.VISION_PROVEEDOR=='vision_local':return await inventario_subir(req)
    form = await req.form()
    archivo = form.get("video")
    if archivo is None:
        return ok({"error": "Falta el archivo 'video'"}, 400)
    rid = f"REC-{db.hoy():%Y%m%d}-{uuid.uuid4().hex[:4]}"
    carpeta = CARPETA / rid
    carpeta.mkdir(parents=True, exist_ok=True)
    ext = (archivo.filename or "video.mp4").rsplit(".", 1)[-1].lower()
    ruta = carpeta / f"video.{ext if ext in ('mp4', 'mov', 'avi', 'mkv', 'm4v') else 'mp4'}"
    ruta.write_bytes(await archivo.read())
    try:
        res = await run_in_threadpool(analizar_video, db, ruta, rid, form.get("zona") or None)
    except SystemExit as e:
        return ok({"error": str(e)}, 400)
    return ok(res)


# ------------------------------------------------------------------------------------------ agente del recorrido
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


# ------------------------------------------------------------------------------------------ inventario por video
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
    final=ruta
    if config.VISION_PROVEEDOR=='vision_local':ruta=carpeta/'subiendo.part'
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
    if config.VISION_PROVEEDOR=='vision_local':
        ruta.replace(final)
        return ok(dict(en_vision=True,id=iid))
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
    if config.VISION_PROVEEDOR == 'vision_local':
        return ok({"error":"Carga una grabación real desde Vision. No se simularon resultados."},409)
    if not config.vision_real():
        return ok({"error": "Reanalizar necesita visión real (FAENA_VISION_PROVEEDOR=bedrock en .env)."}, 400)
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


async def vivo_iniciar(_):
    if config.VISION_PROVEEDOR == 'vision_local':
        return ok({"error":"Carga una grabación real desde Vision. No se simularon resultados."},409)
    s = SesionVivo(db)
    SESIONES_VIVO[s.id] = s
    return ok(s.estado())


async def vivo_cuadro(req: Request):
    s = SESIONES_VIVO.get(req.path_params["sid"])
    if not s:
        return ok({"error": "sesión no encontrada"}, 404)
    datos = await req.body()
    if req.headers.get("content-type", "").startswith("multipart"):
        form = await req.form()
        datos = await form["cuadro"].read()
    return ok(await run_in_threadpool(s.agregar, datos))


async def vivo_zona(req: Request):
    s = SESIONES_VIVO.get(req.path_params["sid"])
    if not s:
        return ok({"error": "sesión no encontrada"}, 404)
    b = await cuerpo(req)
    res = await run_in_threadpool(s.fijar_zona, b.get("zona", ""))
    return ok(res, 400 if res.get("error") else 200)


async def zonas(_):
    return ok(zonas_obra(db))


async def gasto_ia(_):
    return ok(uso_ia.resumen_mes(db))


async def vivo_estado(req: Request):
    s = SESIONES_VIVO.get(req.path_params["sid"])
    return ok(s.estado() if s else {"error": "sesión no encontrada"}, 200 if s else 404)


async def vivo_terminar(req: Request):
    s = SESIONES_VIVO.pop(req.path_params["sid"], None)
    if not s:
        return ok({"error": "sesión no encontrada"}, 404)
    return ok(await run_in_threadpool(s.terminar))


@asynccontextmanager
async def ciclo_vida(_app):
    _preparar_db()
    mon = MonitorEnSegundoPlano(db, config.MONITOR_SEGUNDOS)
    mon.iniciar()
    yield
    mon.detener()


rutas = [
    Route("/", inventario_pagina), Route("/inventario", inventario_pagina), Route("/panel", inicio), Route("/captura", captura), Route("/camara", camara),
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
    Route("/api/estado", estado), Route("/api/chat", chat, methods=["POST"]),
    Route("/api/actividad", actividad), Route("/api/alertas", alertas),
    Route("/api/alertas/{id:int}/resolver", cerrar_alerta, methods=["POST"]),
    Route("/api/decisiones", decisiones), Route("/api/decisiones/{id:int}", resolver, methods=["POST"]),
    Route("/api/reloj", reloj, methods=["POST"]), Route("/api/monitor", monitor, methods=["POST"]),
    Route("/api/demo/postergar", demo_postergar, methods=["POST"]), Route("/api/demo/reset", demo_reset, methods=["POST"]),
    Route("/api/demo/recorrido", demo_recorrido, methods=["POST"]),
    Route("/api/whatsapp/twilio", whatsapp_twilio, methods=["POST"]),
    Route("/api/canal/estado", canal_estado), Route("/api/canal/mensajes", canal_mensajes),
    Route("/api/plata-parada", plata_parada_api), Route("/api/camaras/{id}/foto", camara_foto_ahora, methods=["POST"]),
    Route("/api/auditoria", auditoria), Route("/api/usuarios", usuarios), Route("/api/tabla/{nombre}", tabla),
    Route("/api/recorrido", subir_recorrido, methods=["POST"]),
    Route("/api/vivo/iniciar", vivo_iniciar, methods=["POST"]),
    Route("/api/vivo/{sid}/cuadro", vivo_cuadro, methods=["POST"]),
    Route("/api/vivo/{sid}/zona", vivo_zona, methods=["POST"]), Route("/api/zonas", zonas), Route("/api/gasto-ia", gasto_ia),
    Route("/api/vivo/{sid}", vivo_estado), Route("/api/vivo/{sid}/terminar", vivo_terminar, methods=["POST"]),
    Mount("/web", StaticFiles(directory=WEB), name="web"),
]
CARPETA.mkdir(parents=True, exist_ok=True)
INV.CARPETA.mkdir(parents=True, exist_ok=True)
rutas.append(Mount("/inventarios", StaticFiles(directory=INV.CARPETA), name="inventarios"))
rutas.append(Mount("/recorridos", StaticFiles(directory=CARPETA), name="recorridos"))
(config.DB_PATH.parent / "camaras").mkdir(parents=True, exist_ok=True)
rutas.append(Mount("/camaras", StaticFiles(directory=config.DB_PATH.parent / "camaras"), name="camaras"))  # /camaras/<base>/...

app = Starlette(routes=rutas, lifespan=ciclo_vida)
app.add_middleware(acceso_movil.AccesoMovil)   # no hace nada salvo FAENA_PLATAFORMA_LAN=1
