"""
Respaldo de la evidencia fotográfica en Amazon S3.

Cada foto que FAENA guarda (la diaria de cada cámara y las evidencias de cada recorrido) entra a una cola
(`fotos_nube`). El monitor la sube a S3 cada minuto. Si no hay internet o S3 falla, la foto queda pendiente y se
reintenta. La copia local nunca se borra: FAENA sigue funcionando sin conexión.

Cada objeto lleva su huella SHA-256 en los metadatos. Así se puede comprobar después que la evidencia no se
modificó (principio "verificar, no creer"). El bucket debe ser privado.
Apagado mientras falten FAENA_S3_BUCKET y las claves de AWS en .env.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import config
from .db import DB
from .eventos import registrar

MAX_INTENTOS = 5


# ------------------------------------------------------------------------------------------ funciones puras
def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "obra"


def clave_s3(prefijo: str, entorno: str, tipo: str, fecha_iso: str, ref: str, nombre: str) -> str:
    """Ubicación ordenada y estable en el bucket: obra/entorno/tipo/AAAA-MM-DD/ref/archivo."""
    # El prefijo puede traer carpetas (p. ej. "raw/empresa-001/obra-001"): se respeta cada nivel.
    prefijo = "/".join(slug(p) for p in (prefijo or "").replace("\\", "/").split("/") if p.strip())
    partes = [prefijo, slug(entorno), slug(tipo), fecha_iso[:10], ref, nombre]
    return "/".join(p.strip("/").replace("\\", "/") for p in partes if p)


def huella(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest()


# ------------------------------------------------------------------------------------------ cola
def configurada() -> bool:
    return bool(config.S3_BUCKET and config.AWS_ACCESS_KEY_ID and config.AWS_SECRET_ACCESS_KEY)


def _prefijo(db: DB) -> str:
    return config.S3_PREFIJO or (db.get_config("obra") or {}).get("nombre", "obra")


def encolar(db: DB, ruta: Path | str, tipo: str, fecha_iso: str, ref: str = "") -> None:
    ruta = Path(ruta)
    clave = clave_s3(_prefijo(db), config.ENTORNO, tipo, fecha_iso, ref, ruta.name)
    db.ejecutar("INSERT OR IGNORE INTO fotos_nube (ruta_local, clave, tipo, fecha, ref, estado, intentos) "
                "VALUES (?,?,?,?,?, 'pendiente', 0)", (str(ruta), clave, tipo, fecha_iso, ref))


def _encolar_camaras(db: DB) -> None:
    """Las fotos de cámara ya quedan en `camara_fotos`; se suman a la cola las que falten."""
    for f in db.q("SELECT camara_id, fecha, ruta FROM camara_fotos WHERE ruta NOT IN (SELECT ruta_local FROM fotos_nube)"):
        encolar(db, f["ruta"], "camara", f["fecha"], f["camara_id"])


def cliente_s3():
    import boto3  # solo se necesita con la nube activada
    return boto3.client("s3", region_name=config.S3_REGION or None,
                        aws_access_key_id=config.AWS_ACCESS_KEY_ID, aws_secret_access_key=config.AWS_SECRET_ACCESS_KEY)


def subir_pendientes(db: DB, cliente=None, limite: int = 50) -> dict:
    if cliente is None and not configurada():
        return {"estado": "apagada"}
    _encolar_camaras(db)
    filas = db.q("SELECT * FROM fotos_nube WHERE estado IN ('pendiente','error') AND intentos < ? ORDER BY id LIMIT ?",
                 (MAX_INTENTOS, limite))
    if not filas:
        return {"estado": "al_dia", "subidas": 0}
    try:
        cliente = cliente or cliente_s3()
    except Exception as e:  # sin boto3 o configuración inválida: no se pierde nada, queda pendiente
        return {"estado": "error", "error": str(e)[:200]}
    subidas, errores = [], 0
    for f in filas:
        ahora = datetime.now().isoformat(timespec="seconds")
        try:
            datos = Path(f["ruta_local"]).read_bytes()
            sha = huella(datos)
            cliente.put_object(Bucket=config.S3_BUCKET, Key=f["clave"], Body=datos, ContentType="image/jpeg",
                               ServerSideEncryption="AES256",
                               Metadata={"sha256": sha, "tipo": f["tipo"], "fecha": f["fecha"], "ref": f["ref"] or "",
                                         "entorno": config.ENTORNO, "origen": "faena-ai"})
            db.ejecutar("UPDATE fotos_nube SET estado='subida', sha256=?, subida_en=?, error=NULL WHERE id=?", (sha, ahora, f["id"]))
            subidas.append(f["clave"])
        except FileNotFoundError:
            db.ejecutar("UPDATE fotos_nube SET estado='sin_archivo', error='La foto local ya no existe' WHERE id=?", (f["id"],))
            errores += 1
        except Exception as e:
            db.ejecutar("UPDATE fotos_nube SET estado='error', intentos=intentos+1, error=? WHERE id=?", (str(e)[:300], f["id"]))
            errores += 1
    if subidas or errores:
        registrar(db, "accion", "respaldar_fotos_nube", {"bucket": config.S3_BUCKET, "fotos": len(filas)},
                  {"subidas": len(subidas), "errores": errores, "claves": subidas[:20]}, subidas[:20],
                  "Respaldo de evidencia fotográfica en S3 con huella SHA-256", "monitor")
    return {"estado": "ok" if not errores else "con_errores", "subidas": len(subidas), "errores": errores}


def estado(db: DB) -> dict:
    cuenta = {r["estado"]: r["n"] for r in db.q("SELECT estado, COUNT(*) n FROM fotos_nube GROUP BY estado")}
    ultimo = db.uno("SELECT MAX(subida_en) u FROM fotos_nube WHERE estado='subida'")
    return {"configurada": configurada(), "bucket": config.S3_BUCKET or None, "region": config.S3_REGION or None,
            "subidas": cuenta.get("subida", 0), "pendientes": cuenta.get("pendiente", 0) + cuenta.get("error", 0),
            "con_error": cuenta.get("error", 0), "ultima_subida": ultimo["u"] if ultimo else None}
