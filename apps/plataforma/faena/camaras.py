"""
Cámaras fijas de la obra (cámara IP de bodega / patio de acopio).

Cero trabajo adicional: la cámara ya está o se instala una vez. Cada día FAENA guarda una foto y, para cada
"punto vigilado" (un rectángulo de la imagen que se marca una sola vez: el generador, el acopio de malla, los pallets
de cemento), Python compara la foto con la del día anterior. Si la zona no cambia, el material o equipo no se movió.

- La detección de movimiento es una cuenta de píxeles (OpenCV): no usa IA y no inventa nada.
- Qué es cada punto (arriendo ARR-xxx o material MAT-xxx) se configura una vez, igual que los carteles QR.
- El cruce con la plata (tarifas, precios, partidas terminadas) lo hace plata_parada.py con datos de la base.

Cámara real: url rtsp://… (cámaras IP, NVR) o http(s)://…/snapshot.jpg. url "demo" = cámara simulada (rotulada).
"""
from __future__ import annotations

import json
import zlib
import os
from datetime import date, timedelta
from pathlib import Path

import cv2
import numpy as np

from . import config
from . import dominio as D
from .db import DB
from .eventos import registrar

UMBRAL_CAMBIO = 0.06          # fracción de la zona que debe cambiar para considerar que hubo movimiento
INICIO_HISTORIA_DEMO = date(2026, 11, 16)
ARCHIVO_CONFIG = config.RAIZ / "datos" / "camaras.json"   # opcional: cámaras reales (fuera del repositorio)

# Cámara de la demo: patio de acopio y bodega. (id, nombre, x, y, w, h, tipo, referencia, último movimiento, patrón)
CAMARAS_DEMO = [("CAM-BODEGA", "Cámara bodega y patio de acopio", "BODEGA", "demo")]
PUNTOS_DEMO = [
    ("PT-1", "Generador", 0.03, 0.47, 0.21, 0.36, "arriendo", "ARR-019", "2026-12-05", None),
    ("PT-2", "Placa compactadora", 0.27, 0.60, 0.13, 0.24, "arriendo", "ARR-024", "2026-11-19", None),
    ("PT-3", "Malla Acma C-92", 0.43, 0.55, 0.22, 0.30, "material", "MAT-008", "2026-12-03", None),
    ("PT-4", "Cemento (pallets)", 0.68, 0.45, 0.14, 0.38, "material", "MAT-001", None, "diario"),
    ("PT-5", "Terciado moldaje", 0.84, 0.50, 0.13, 0.33, "material", "MAT-012", None, "lmv"),
    ("PT-6", "Lana mineral (repisa)", 0.04, 0.10, 0.20, 0.25, "material", "MAT-022", "2026-12-01", None),
]


def carpeta(db: DB) -> Path:
    """Fotos por base de datos (operación y demo no se mezclan): datos/camaras/<base>/<cámara>/<fecha>.jpg"""
    return db.ruta.parent / "camaras" / db.ruta.stem


# ------------------------------------------------------------------------------------------ funciones puras
def cambio_en_zona(a: np.ndarray, b: np.ndarray, rect: tuple[float, float, float, float]) -> float:
    """Fracción de píxeles de la zona `rect` (x, y, w, h en 0..1) que cambió entre dos fotos.
    Se normaliza el brillo de cada recorte para que el sol, las nubes o la hora no cuenten como movimiento."""
    h, w = a.shape[:2]
    if b.shape[:2] != (h, w):
        b = cv2.resize(b, (w, h))
    x0, y0 = int(rect[0] * w), int(rect[1] * h)
    x1, y1 = int((rect[0] + rect[2]) * w), int((rect[1] + rect[3]) * h)
    ra, rb = (cv2.GaussianBlur(cv2.cvtColor(i[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), (7, 7), 0).astype(np.float32) for i in (a, b))
    ra *= 128 / max(ra.mean(), 1)
    rb *= 128 / max(rb.mean(), 1)
    return float((np.abs(ra - rb) > 28).mean())


# ------------------------------------------------------------------------------------------ cámara simulada
def _ultimo_movimiento(fecha: date, ultimo: str | None, patron: str | None) -> date:
    """Fecha del último día (≤ fecha) en que se movió el objeto, según el guion de la demo."""
    d = fecha
    if ultimo and d > date.fromisoformat(ultimo):
        d = date.fromisoformat(ultimo)
    while d > INICIO_HISTORIA_DEMO - timedelta(days=60):
        if d.weekday() < 5 and (patron != "lmv" or d.weekday() in (0, 2, 4)):
            return d
        d -= timedelta(days=1)
    return d


def _dibujar_objeto(img, x0, y0, x1, y1, tipo: str, rng: np.random.Generator, k: int) -> None:
    """k = número del día del último movimiento: los objetos que se usan quedan distintos cada vez que se mueven."""
    dx = ((k * 7) % 5 - 2) * 7          # al usarlo, el equipo/acopio queda en otra posición
    x0, x1 = x0 + dx, x1 + dx
    w, h = x1 - x0, y1 - y0
    if tipo == "Generador":
        cv2.rectangle(img, (x0 + 8, y0 + h // 4), (x1 - 8, y1 - 10), (30, 170, 230), -1)
        cv2.rectangle(img, (x0 + 20, y0 + h // 3), (x0 + w // 2, y0 + h // 2 + 10), (40, 40, 40), -1)
        for i in range(4):
            cv2.line(img, (x0 + w // 2 + 10, y0 + h // 3 + i * 12), (x1 - 20, y0 + h // 3 + i * 12), (20, 110, 160), 3)
        for cx in (x0 + 25, x1 - 25):
            cv2.circle(img, (cx, y1 - 10), 12, (30, 30, 30), -1)
    elif tipo == "Placa compactadora":
        cv2.rectangle(img, (x0 + 10, y1 - 30), (x1 - 10, y1 - 8), (60, 60, 60), -1)
        cv2.rectangle(img, (x0 + 20, y0 + h // 3), (x1 - 20, y1 - 30), (20, 120, 240), -1)
        cv2.line(img, (x0 + w // 2, y0 + h // 3), (x0 + w // 2 - 20, y0 + 6), (40, 40, 40), 5)
    elif tipo.startswith("Malla"):
        for k in range(6):
            yy = y1 - 12 - k * 9
            cv2.rectangle(img, (x0 + 6 + k * 2, yy - 6), (x1 - 6 - k * 2, yy), (90, 100, 110), -1)
        for xx in range(x0 + 8, x1 - 8, 14):
            cv2.line(img, (xx, y0 + 20), (xx, y1 - 70), (70, 80, 90), 2)
        for yy in range(y0 + 20, y1 - 70, 14):
            cv2.line(img, (x0 + 8, yy), (x1 - 8, yy), (70, 80, 90), 2)
    elif tipo.startswith("Cemento"):
        filas = 3 + k % 5
        dx = 10 if k % 2 else -10
        cv2.rectangle(img, (x0 + 4, y1 - 14), (x1 - 4, y1 - 4), (60, 110, 160), -1)        # pallet
        for f in range(filas):
            for c in range(2):
                xa = x0 + 8 + dx + c * (w // 2 - 6)
                ya = y1 - 14 - (f + 1) * 22
                cv2.rectangle(img, (xa, ya), (xa + w // 2 - 12, ya + 20), (60, 120, 175), -1)
                cv2.rectangle(img, (xa, ya), (xa + w // 2 - 12, ya + 20), (30, 60, 90), 2)
        if k % 3 == 0:                                                                    # carretilla al lado
            cv2.ellipse(img, (x0 + w // 2 + dx, y1 - 30), (28, 14), 0, 0, 360, (60, 60, 200), -1)
    elif tipo.startswith("Terciado"):
        n = 4 + (k * 3) % 12
        for k in range(n):
            yy = y1 - 8 - k * 7
            cv2.rectangle(img, (x0 + 6 + int(rng.integers(0, 8)), yy - 6), (x1 - 6, yy), (40, 90, 150), -1)
    elif tipo.startswith("Lana"):
        cv2.rectangle(img, (x0, y1 - 8), (x1, y1), (80, 80, 80), -1)                       # repisa
        for r in range(2 + k % 4):                                                        # rollos que quedan
            cx = x0 + 22 + r * ((w - 30) // 4)
            cv2.circle(img, (cx, y1 - 30), 20, (40, 170, 220), -1)
            cv2.circle(img, (cx, y1 - 30), 8, (20, 80, 120), -1)


def dibujar_demo(fecha: date, puntos: list[dict], ancho: int = 960, alto: int = 540) -> np.ndarray:
    """Foto sintética de la cámara de bodega para `fecha`. Cada objeto solo cambia los días en que 'se movió'."""
    img = np.zeros((alto, ancho, 3), np.uint8)
    img[:] = (150, 160, 165)                                                               # piso de radier
    cv2.rectangle(img, (0, 0), (ancho, int(alto * 0.40)), (175, 180, 185), -1)             # muro de bodega
    for x in range(0, ancho, 80):
        cv2.line(img, (x, 0), (x, int(alto * 0.40)), (160, 165, 170), 2)
    cv2.line(img, (0, int(alto * 0.40)), (ancho, int(alto * 0.40)), (110, 115, 120), 3)
    for p in puntos:
        mov = _ultimo_movimiento(fecha, p.get("demo_ultimo_mov"), p.get("demo_patron"))
        rng = np.random.default_rng(int(mov.strftime("%Y%m%d")) * 7 + zlib.crc32(p["id"].encode()) % 97)
        x0, y0 = int(p["x"] * ancho), int(p["y"] * alto)
        _dibujar_objeto(img, x0, y0, x0 + int(p["w"] * ancho), y0 + int(p["h"] * alto), p["nombre"], rng, mov.toordinal())
    # iluminación distinta cada día + ruido de sensor: no deben contar como movimiento
    luz = np.random.default_rng(fecha.toordinal())
    img = cv2.convertScaleAbs(img, alpha=float(luz.uniform(0.85, 1.12)), beta=float(luz.uniform(-10, 10)))
    ruido = luz.normal(0, 3, img.shape).astype(np.int16)
    img = np.clip(img.astype(np.int16) + ruido, 0, 255).astype(np.uint8)
    cv2.putText(img, f"CAM-BODEGA  {D.fecha_cl(fecha)} 08:00  (camara simulada)", (12, alto - 12),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    return img


# ------------------------------------------------------------------------------------------ captura real
def capturar_url(url: str) -> np.ndarray:
    """Una foto desde una cámara IP: RTSP/RTMP (cámaras, NVR) o un snapshot JPG por HTTP."""
    if url.startswith(("rtsp://", "rtmp://")) or url.endswith((".m3u8", ".mjpg", ".mjpeg")):
        cap = cv2.VideoCapture(url)
        try:
            for _ in range(5):                       # los primeros cuadros de un stream suelen venir incompletos
                ok, img = cap.read()
            if not ok:
                raise RuntimeError("La cámara no entregó imagen")
            return img
        finally:
            cap.release()
    import requests
    r = requests.get(url, timeout=15)
    r.raise_for_status()
    img = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("La respuesta de la cámara no es una imagen")
    return img


# ------------------------------------------------------------------------------------------ base de datos
def puntos(db: DB, camara_id: str) -> list[dict]:
    return db.q("SELECT * FROM camara_puntos WHERE camara_id=? ORDER BY id", (camara_id,))


def cargar_demo(db: DB) -> None:
    """Instala la cámara de la demo (o las reales de datos/camaras.json) y genera su historial de fotos."""
    camaras, pts = CAMARAS_DEMO, [("CAM-BODEGA", *p) for p in PUNTOS_DEMO]
    url_env = os.environ.get("FAENA_CAMARA_BODEGA_URL", "")
    if ARCHIVO_CONFIG.exists():
        cfg = json.loads(ARCHIVO_CONFIG.read_text(encoding="utf-8"))
        camaras = [(c["id"], c["nombre"], c.get("zona", "BODEGA"), c["url"]) for c in cfg]
        pts = [(c["id"], p["id"], p["nombre"], p["x"], p["y"], p["w"], p["h"], p["tipo"], p["referencia"], None, None)
               for c in cfg for p in c["puntos"]]
    elif url_env:
        camaras = [(c[0], c[1], c[2], url_env) for c in camaras]
    with db.tx() as c:
        c.execute("DELETE FROM camaras"); c.execute("DELETE FROM camara_puntos")
        c.execute("DELETE FROM camara_fotos"); c.execute("DELETE FROM camara_cambios")
        c.executemany("INSERT INTO camaras VALUES (?,?,?,?,?)", [(*cam, int(cam[3] == "demo")) for cam in camaras])
        c.executemany("INSERT INTO camara_puntos VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      [(p[1], p[0], *p[2:]) for p in pts])
    for cam in db.q("SELECT * FROM camaras WHERE es_simulada=1"):
        d = INICIO_HISTORIA_DEMO
        while d <= db.hoy():
            tomar_foto(db, cam["id"], d, registrar_evento=False)
            d += timedelta(days=1)


def tomar_foto(db: DB, camara_id: str, fecha: date | None = None, registrar_evento: bool = True) -> dict:
    """Guarda la foto del día y mide cuánto cambió cada punto vigilado respecto de la foto anterior."""
    fecha = fecha or db.hoy()
    cam = db.uno("SELECT * FROM camaras WHERE id=?", (camara_id,))
    if not cam:
        return {"error": f"Cámara {camara_id} no existe"}
    pts = puntos(db, camara_id)
    existe = db.uno("SELECT ruta FROM camara_fotos WHERE camara_id=? AND fecha=?", (camara_id, fecha.isoformat()))
    if existe:
        return {"camara": camara_id, "fecha": fecha.isoformat(), "ruta": existe["ruta"], "nueva": False}
    try:
        img = dibujar_demo(fecha, pts) if cam["es_simulada"] else capturar_url(cam["url"])
    except Exception as e:
        registrar(db, "error", "camara", {"camara": camara_id}, {"error": str(e)[:200]}, [camara_id],
                  "La cámara no respondió; no se asume nada sobre lo que hay en bodega", "monitor")
        return {"error": f"La cámara {camara_id} no respondió: {e}"}
    ruta = carpeta(db) / camara_id / f"{fecha.isoformat()}.jpg"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(ruta), img, [cv2.IMWRITE_JPEG_QUALITY, 82])
    previa = db.uno("SELECT ruta FROM camara_fotos WHERE camara_id=? AND fecha<? ORDER BY fecha DESC LIMIT 1",
                    (camara_id, fecha.isoformat()))
    cambios = {}
    if previa and Path(previa["ruta"]).exists():
        ant = cv2.imread(previa["ruta"])
        for p in pts:
            cambios[p["id"]] = round(cambio_en_zona(ant, img, (p["x"], p["y"], p["w"], p["h"])), 4)
            db.ejecutar("INSERT OR REPLACE INTO camara_cambios VALUES (?,?,?,?)", (camara_id, p["id"], fecha.isoformat(), cambios[p["id"]]))
    db.ejecutar("INSERT INTO camara_fotos (camara_id, fecha, ruta, origen) VALUES (?,?,?,?)",
                (camara_id, fecha.isoformat(), str(ruta), "simulada" if cam["es_simulada"] else "camara"))
    if registrar_evento:
        registrar(db, "percepcion", "camara_foto", {"camara": camara_id, "fecha": fecha.isoformat()}, {"cambios": cambios},
                  [camara_id], "Foto diaria de la cámara y medición de movimiento por punto vigilado", "monitor")
    return {"camara": camara_id, "fecha": fecha.isoformat(), "ruta": str(ruta), "nueva": True, "cambios": cambios}


def estado_camara(db: DB, camara_id: str) -> dict:
    """Días sin movimiento de cada punto vigilado (cálculo en Python sobre el historial de fotos)."""
    hoy = db.hoy()
    cam = db.uno("SELECT * FROM camaras WHERE id=?", (camara_id,))
    foto = db.uno("SELECT fecha, ruta FROM camara_fotos WHERE camara_id=? ORDER BY fecha DESC LIMIT 1", (camara_id,))
    res = []
    for p in puntos(db, camara_id):
        serie = [(date.fromisoformat(r["fecha"]), r["cambio"]) for r in
                 db.q("SELECT fecha, cambio FROM camara_cambios WHERE camara_id=? AND punto_id=?", (camara_id, p["id"]))]
        quieto = D.dias_sin_movimiento(serie, hoy, UMBRAL_CAMBIO)
        res.append({"punto": p["id"], "nombre": p["nombre"], "tipo": p["tipo"], "referencia": p["referencia"],
                    "rect": [p["x"], p["y"], p["w"], p["h"]], "dias_sin_movimiento": quieto["dias"],
                    "sin_movimiento_desde": quieto["desde"].isoformat() if quieto["desde"] else None, "al_menos": quieto["al_menos"]})
    return {"camara": camara_id, "nombre": cam["nombre"] if cam else camara_id, "zona": cam["zona"] if cam else None,
            "simulada": bool(cam and cam["es_simulada"]), "fecha_foto": foto["fecha"] if foto else None,
            "foto": f"/camaras/{db.ruta.stem}/{camara_id}/{Path(foto['ruta']).name}" if foto else None, "puntos": res,
            "fotos_en_historial": db.uno("SELECT COUNT(*) n FROM camara_fotos WHERE camara_id=?", (camara_id,))["n"]}


def capturar_todas(db: DB) -> list[dict]:
    return [tomar_foto(db, c["id"]) for c in db.q("SELECT id FROM camaras")]
