"""Importación de predicciones de modelos (resultados JSON existentes). Nunca se ejecuta un modelo aquí.

Formatos reconocidos (detección automática, o `formato=` explícito):
- "nova_bedrock": respuesta cruda de Bedrock Converse (output.message.content[0].text con un JSON de materiales).
- "observaciones": JSON de materiales ya parseado ({"materiales": [{"nombre", "cantidad_visible", …}]}).
  → solo CANTIDADES por material, sin coordenadas: alcance = imagen completa. Se evalúa solo el error de conteo.
- "dino": {"dimensiones": [ancho, alto], "detecciones": [{"clase", "puntaje", "caja": [x1, y1, x2, y2]}]}
  → cajas en píxeles de la imagen completa (derecha/abajo exclusivos, según API_VISION.md de Codex).
- "sam": [{"score", "p": [[x, y], …]}] → polígonos RELATIVOS AL RECORTE (`region`): se les suma (x1, y1) del recorte.
  Se exige la región; sin ella no se puede ubicar la máscara en la foto.
- "yolo_json" / "faena": [{"clase" | "etiqueta", "score" | "puntaje", "bbox" | "caja": [x1,y1,x2,y2], "poligono"?}] (futuro).

El archivo original se copia tal cual a data/predicciones_importadas/<lote>/ con su SHA-256. Las predicciones no se
editan nunca: una corrección es una anotación humana, en otra tabla.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import catalogo as CAT
from . import config
from .db import DB, ahora

# Etiquetas que usan los modelos → clase del catálogo. "aproximado" = la etiqueta del modelo es más amplia que la clase.
MAPA_ETIQUETAS = {
    "tablas": ("MAD-TAB", "exacto"), "tabla": ("MAD-TAB", "exacto"), "madera": ("MAD-TAB", "aproximado"),
    "maderas": ("MAD-TAB", "aproximado"), "wood": ("MAD-TAB", "aproximado"), "lumber": ("MAD-TAB", "exacto"),
    "sacos": ("CEM-SCE", "aproximado"), "saco de cemento": ("CEM-SCE", "exacto"), "sacos de cemento": ("CEM-SCE", "exacto"),
    "cemento": ("CEM-SCE", "aproximado"), "bloques": ("ALB-BLO", "exacto"), "bloques de concreto": ("ALB-BLO", "exacto"),
    "bloque": ("ALB-BLO", "exacto"), "ladrillos": ("ALB-LAD", "exacto"), "ladrillo": ("ALB-LAD", "exacto"), "brick": ("ALB-LAD", "exacto"),
    "acero": ("ACE-BCO", "aproximado"), "varillas de acero": ("ACE-BCO", "aproximado"), "fierro": ("ACE-BCO", "aproximado"),
    "barras": ("ACE-BCO", "aproximado"), "rebar": ("ACE-BCO", "exacto"), "tuberias": ("TUB-PVS", "aproximado"),
}


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


def mapear(etiqueta: str) -> tuple[str | None, str]:
    c = CAT.buscar(etiqueta)
    if c:
        return c["id"], "exacto"
    m = MAPA_ETIQUETAS.get(_norm(etiqueta))
    if m:
        return CAT.POR_CODIGO[m[0]]["id"], m[1]
    return None, "sin_mapeo"


def _json_de_texto(texto: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", texto, re.S) or re.search(r"(\{.*\})", texto, re.S)
    if not m:
        raise ValueError("La respuesta del modelo no contiene JSON")
    return json.loads(m.group(1))


def detectar_formato(d) -> str:
    if isinstance(d, dict) and "output" in d and "message" in (d.get("output") or {}):
        return "nova_bedrock"
    if isinstance(d, dict) and "materiales" in d:
        return "observaciones"
    if isinstance(d, dict) and "detecciones" in d:
        return "dino"
    if isinstance(d, list) and d and isinstance(d[0], dict) and "p" in d[0]:
        return "sam"
    if isinstance(d, list) and (not d or isinstance(d[0], dict)):
        return "yolo_json"
    raise ValueError("Formato de predicciones no reconocido")


def _filas(formato: str, d, img: dict, region: list[float] | None) -> tuple[list[dict], dict]:
    """→ (predicciones, info). Valida dimensiones y coordenadas contra la imagen."""
    W, H = img["ancho"], img["alto"]
    out, info = [], {}
    if formato in ("nova_bedrock", "observaciones"):
        if formato == "nova_bedrock":
            info["uso_tokens"] = d.get("usage")
            d = _json_de_texto("".join(b.get("text", "") for b in d["output"]["message"]["content"]))
        info["estado_modelo"] = d.get("estado")
        for m in d.get("materiales", []):
            cid, calidad = mapear(m.get("nombre") or m.get("categoria") or "")
            cant = m.get("cantidad_visible")
            out.append({"etiqueta": m.get("nombre"), "clase_id": cid, "salida": "conteo", "region": None,
                        "cantidad": int(cant) if isinstance(cant, (int, float)) else None, "bbox": None, "poligono": None,
                        "score": None, "crudo": {**m, "mapeo": calidad}})
        info["contenido"] = d
    elif formato == "dino":
        dims = d.get("dimensiones")
        if dims and list(dims) != [W, H]:
            raise ValueError(f"Las detecciones son de una imagen de {dims[0]}×{dims[1]} y esta mide {W}×{H}")
        info["umbral"] = d.get("umbral"); info["estado_modelo"] = d.get("estado")
        for x in d.get("detecciones", []):
            x1, y1, x2, y2 = (float(v) for v in x["caja"])
            if not (0 <= x1 < x2 <= W and 0 <= y1 < y2 <= H):
                raise ValueError(f"Caja fuera de la imagen: {x['caja']}")
            cid, calidad = mapear(x.get("clase", ""))
            out.append({"etiqueta": x.get("clase"), "clase_id": cid, "salida": "bbox", "region": None, "cantidad": 1,
                        "bbox": [x1, y1, x2, y2], "poligono": None, "score": x.get("puntaje"), "crudo": {**x, "mapeo": calidad}})
    elif formato == "sam":
        if not region:
            raise ValueError("Las máscaras de SAM son relativas a un recorte: indica la región [x1, y1, x2, y2]")
        rx1, ry1, rx2, ry2 = region
        if not (0 <= rx1 < rx2 <= W and 0 <= ry1 < ry2 <= H):
            raise ValueError("La región sale de la imagen")
        for k, x in enumerate(d):
            pts = [[float(px) + rx1, float(py) + ry1] for px, py in x["p"]]
            if any(not (rx1 - 1 <= px <= rx2 + 1 and ry1 - 1 <= py <= ry2 + 1) for px, py in pts):
                raise ValueError(f"El segmento {k} queda fuera del recorte: ¿las coordenadas ya eran absolutas?")
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            out.append({"etiqueta": "segmento", "clase_id": None, "salida": "mascara", "region": region, "cantidad": 1,
                        "bbox": [min(xs), min(ys), max(xs), max(ys)], "poligono": pts, "score": x.get("score"),
                        "crudo": {**x, "indice": k}})
        info["transformacion"] = f"puntos relativos al recorte + ({rx1:g}, {ry1:g})"
    else:  # yolo_json / faena
        for x in d:
            caja = x.get("bbox") or x.get("caja")
            et = x.get("clase") or x.get("etiqueta") or ""
            cid, calidad = mapear(et)
            out.append({"etiqueta": et, "clase_id": cid, "salida": "mascara" if x.get("poligono") else "bbox",
                        "region": region, "cantidad": 1, "bbox": [float(v) for v in caja] if caja else None,
                        "poligono": x.get("poligono"), "score": x.get("score", x.get("puntaje")), "crudo": {**x, "mapeo": calidad}})
    return out, info


def importar(db: DB, datos: bytes, nombre_archivo: str, imagen_id: str, modelo: str, version: str, usuario: str,
             formato: str | None = None, region=None, clase_por_defecto: str | None = None, notas: str | None = None) -> dict:
    img = db.uno("SELECT * FROM imagenes WHERE id=?", (imagen_id,))
    if not img:
        raise KeyError(imagen_id)
    if isinstance(region, str) and region.strip():
        region = json.loads(region) if region.strip().startswith("[") else [float(v) for v in region.split(",")]
    region = [float(v) for v in region] if region else None
    d = json.loads(datos.decode("utf-8"))
    formato = formato or detectar_formato(d)
    filas, info = _filas(formato, d, img, region)
    if clase_por_defecto:
        c = CAT.buscar(clase_por_defecto)
        if not c:
            raise ValueError(f"Clase desconocida: {clase_por_defecto}")
        for f in filas:
            f["clase_id"] = f["clase_id"] or c["id"]
    sha = hashlib.sha256(datos).hexdigest()
    # mismo contenido ya importado para esta imagen (p. ej. la respuesta cruda de Nova y su versión parseada)
    huella = hashlib.sha256(json.dumps([(f["etiqueta"], f["cantidad"], f["bbox"], f["poligono"]) for f in filas],
                                       default=str).encode()).hexdigest()
    for previo in db.q("SELECT * FROM lotes_prediccion WHERE imagen_id=?", (imagen_id,)):
        if previo["sha256"] == sha or json.loads(previo["notas"] or "{}").get("huella_contenido") == huella:
            return {"lote": previo, "repetido": True, "predicciones": len(filas)}
    lote = f"LOTE-{datetime.now():%Y%m%d%H%M%S}-{sha[:6]}"
    carpeta = config.PREDICCIONES / lote
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / Path(nombre_archivo).name).write_bytes(datos)          # copia exacta del original
    meta = {"huella_contenido": huella, "archivo_original": nombre_archivo, "info": info, "notas": notas}
    db.ex("INSERT INTO lotes_prediccion (id, modelo, version, archivo, sha256, formato, imagen_id, region, importado, notas) "
          "VALUES (?,?,?,?,?,?,?,?,?,?)", (lote, modelo, version, f"{lote}/{Path(nombre_archivo).name}", sha, formato, imagen_id,
                                          json.dumps(region) if region else None, ahora(), json.dumps(meta, ensure_ascii=False, default=str)))
    for f in filas:
        db.ex("INSERT INTO predicciones (lote_id, imagen_id, modelo, version, etiqueta, clase_id, salida, region, cantidad, bbox, "
              "poligono, score, crudo) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (lote, imagen_id, modelo, version, f["etiqueta"], f["clase_id"], f["salida"],
               json.dumps(f["region"]) if f["region"] else None, f["cantidad"], json.dumps(f["bbox"]) if f["bbox"] else None,
               json.dumps(f["poligono"]) if f["poligono"] else None, f["score"], json.dumps(f["crudo"], ensure_ascii=False, default=str)))
    db.registrar(usuario, "lotes_prediccion", lote, "importar", despues={"modelo": modelo, "version": version, "formato": formato,
                                                                         "imagen": imagen_id, "n": len(filas), "sha256": sha})
    return {"lote": db.uno("SELECT * FROM lotes_prediccion WHERE id=?", (lote,)), "repetido": False, "predicciones": len(filas)}


def de_fila(f: dict) -> dict:
    f = dict(f)
    for k in ("region", "bbox", "poligono", "crudo"):
        f[k] = json.loads(f[k]) if f.get(k) else None
    c = CAT.POR_ID.get(f.get("clase_id"))
    f["clase_codigo"] = c["codigo"] if c else None
    return f


def listar(db: DB, imagen_id: str, lote_id: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM predicciones WHERE imagen_id=?", [imagen_id]
    if lote_id:
        sql += " AND lote_id=?"; args.append(lote_id)
    return [de_fila(f) for f in db.q(sql + " ORDER BY id", args)]


def lotes(db: DB, imagen_id: str | None = None) -> list[dict]:
    sql = "SELECT l.*, (SELECT COUNT(*) FROM predicciones p WHERE p.lote_id=l.id) n FROM lotes_prediccion l"
    filas = db.q(sql + (" WHERE imagen_id=?" if imagen_id else "") + " ORDER BY importado", (imagen_id,) if imagen_id else ())
    for f in filas:
        f["region"] = json.loads(f["region"]) if f.get("region") else None
        f["notas"] = json.loads(f["notas"]) if f.get("notas") else None
    return filas
