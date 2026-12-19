"""Importación de imágenes: fotos sueltas, carpetas y cuadros de video.

- El archivo original se copia TAL CUAL a data/imagenes_originales/<sha[:2]>/<sha>.<ext> y nunca se modifica.
- Identidad por SHA-256: la misma foto importada dos veces no se duplica (se informa como repetida).
- Los cuadros de un video comparten `grupo_escena` = el video, para que nunca se repartan entre entrenamiento y prueba.
"""
from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import config
from .db import DB, ahora

CAMPOS_META = ("empresa", "obra", "zona", "categoria", "grupo_escena", "procedencia", "licencia",
               "calidad_imagen", "angulo", "distancia_m", "iluminacion", "notas")


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


def _nuevo_id(db: DB) -> str:
    n = db.uno("SELECT COUNT(*) n FROM imagenes")["n"] + 1
    while db.uno("SELECT 1 FROM imagenes WHERE id=?", (f"IMG-{n:05d}",)):
        n += 1
    return f"IMG-{n:05d}"


def _miniatura(ruta: Path, sha: str) -> None:
    destino = config.MINIATURAS / f"{sha}.jpg"
    if destino.exists():
        return
    with Image.open(ruta) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((320, 320))
        im.save(destino, "JPEG", quality=80)


def importar_bytes(db: DB, datos: bytes, nombre: str, usuario: str, meta: dict | None = None) -> dict:
    """Devuelve {"imagen": fila, "repetida": bool}. Lanza ValueError si no es una imagen legible."""
    ext = Path(nombre).suffix.lower()
    if ext not in config.EXTENSIONES_IMAGEN:
        raise ValueError(f"Formato no soportado: {nombre}")
    sha = sha256_bytes(datos)
    previa = db.uno("SELECT * FROM imagenes WHERE sha256=?", (sha,))
    if previa:
        return {"imagen": previa, "repetida": True}
    destino = config.ORIGINALES / sha[:2] / f"{sha}{ext}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(datos)
    try:
        with Image.open(destino) as im:
            # ancho y alto tal como se ve la foto (respetando la orientación EXIF): las coordenadas se guardan así
            ancho, alto = ImageOps.exif_transpose(im).size
        _miniatura(destino, sha)
    except Exception as e:
        destino.unlink(missing_ok=True)
        raise ValueError(f"No es una imagen legible: {nombre} ({e})")
    meta = {k: v for k, v in (meta or {}).items() if k in CAMPOS_META and v not in (None, "")}
    iid = _nuevo_id(db)
    fila = {"id": iid, "sha256": sha, "archivo": str(destino.relative_to(config.ORIGINALES)), "nombre_original": nombre,
            "ancho": ancho, "alto": alto, "estado": "SIN_ETIQUETAR", "creado": ahora(), "modificado": ahora(),
            "modificado_por": usuario, **meta}
    if "video_origen" in (meta or {}):
        fila["video_origen"] = meta["video_origen"]
    cols = ", ".join(fila)
    db.ex(f"INSERT INTO imagenes ({cols}) VALUES ({', '.join('?' * len(fila))})", list(fila.values()))
    db.registrar(usuario, "imagenes", iid, "importar", despues={"nombre": nombre, "sha256": sha, **meta})
    return {"imagen": db.uno("SELECT * FROM imagenes WHERE id=?", (iid,)), "repetida": False}


def importar_carpeta(db: DB, carpeta: Path, usuario: str, meta: dict | None = None, recursivo: bool = True) -> dict:
    """Importa las imágenes de una carpeta local (no modifica ni mueve los archivos de origen)."""
    carpeta = Path(carpeta).expanduser()
    if not carpeta.is_dir():
        raise ValueError(f"No existe la carpeta {carpeta}")
    archivos = sorted(p for p in (carpeta.rglob("*") if recursivo else carpeta.iterdir())
                      if p.is_file() and p.suffix.lower() in config.EXTENSIONES_IMAGEN)
    res = {"importadas": [], "repetidas": [], "errores": []}
    for p in archivos:
        m = dict(meta or {})
        # por defecto, cada subcarpeta es una escena (evita fugas entre conjuntos)
        if not m.get("grupo_escena"):
            m["grupo_escena"] = f"carpeta:{p.parent.relative_to(carpeta) if p.parent != carpeta else carpeta.name}"
        try:
            r = importar_bytes(db, p.read_bytes(), p.name, usuario, m)
            res["repetidas" if r["repetida"] else "importadas"].append(r["imagen"]["id"])
        except ValueError as e:
            res["errores"].append(str(e))
    return res


def extraer_cuadros(db: DB, ruta_video: Path, usuario: str, cada_seg: float = 1.0, max_cuadros: int = 200,
                    meta: dict | None = None, umbral_parecido: float = 0.0) -> dict:
    """Saca un cuadro cada `cada_seg` segundos (máx. `max_cuadros`) y lo importa como PNG sin pérdida.
    Si umbral_parecido > 0, omite cuadros casi idénticos al anterior (diferencia media normalizada < umbral)."""
    cap = cv2.VideoCapture(str(ruta_video))
    if not cap.isOpened():
        raise ValueError("No se pudo abrir el video (prueba con MP4/MOV en H.264)")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paso = max(1, int(round(fps * cada_seg)))
    if total and max_cuadros and total / paso > max_cuadros:
        paso = int(np.ceil(total / max_cuadros))
    datos_video = Path(ruta_video).read_bytes()
    vid = f"video:{sha256_bytes(datos_video)[:12]}"
    m = dict(meta or {})
    if not m.get("grupo_escena"):
        m["grupo_escena"] = vid
    res = {"video": vid, "importadas": [], "repetidas": [], "omitidas_parecidas": 0}
    i, previo = 0, None
    while True:
        if not cap.grab():
            break
        if i % paso == 0:
            ok, img = cap.retrieve()
            if ok:
                chico = cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 36)).astype(np.float32) / 255
                if umbral_parecido and previo is not None and float(np.abs(chico - previo).mean()) < umbral_parecido:
                    res["omitidas_parecidas"] += 1
                else:
                    ok, png = cv2.imencode(".png", img)
                    r = importar_bytes(db, png.tobytes(), f"{Path(ruta_video).stem}_t{i / fps:07.2f}s.png", usuario,
                                       {**m, "procedencia": m.get("procedencia") or f"cuadro de {Path(ruta_video).name}"})
                    if not r["repetida"]:
                        db.ex("UPDATE imagenes SET video_origen=?, cuadro=? WHERE id=?", (vid, i, r["imagen"]["id"]))
                    res["repetidas" if r["repetida"] else "importadas"].append(r["imagen"]["id"])
                    previo = chico
        i += 1
        if max_cuadros and len(res["importadas"]) + len(res["repetidas"]) >= max_cuadros and not total:
            break
    cap.release()
    return res


def ruta_original(fila: dict) -> Path:
    return config.ORIGINALES / fila["archivo"]


def actualizar_meta(db: DB, iid: str, cambios: dict, usuario: str) -> dict:
    fila = db.uno("SELECT * FROM imagenes WHERE id=?", (iid,))
    if not fila:
        raise KeyError(iid)
    cambios = {k: v for k, v in cambios.items() if k in CAMPOS_META}
    if not cambios:
        return fila
    db.ex(f"UPDATE imagenes SET {', '.join(f'{k}=?' for k in cambios)}, modificado=?, modificado_por=? WHERE id=?",
          [*cambios.values(), ahora(), usuario, iid])
    db.registrar(usuario, "imagenes", iid, "editar", antes={k: fila.get(k) for k in cambios}, despues=cambios)
    return db.uno("SELECT * FROM imagenes WHERE id=?", (iid,))


def copiar_externa(origen: Path, destino_dir: Path) -> Path:
    """Copia un archivo externo (p. ej. la foto de Codex) a una carpeta propia, sin tocar el original."""
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / origen.name
    shutil.copy2(origen, destino)
    return destino
