"""Comparación de UN lote de predicciones contra la referencia HUMANA de una imagen (objeto por objeto y conteo).

Principios:
- La referencia es siempre humana: anotaciones de una sesión de conteo cerrada + su conteo registrado.
  Sin referencia humana no se calcula nada (se responde "sin_referencia").
- Alcance espacial: se compara solo dentro de la región del conteo humano. Una predicción de la foto completa
  (p. ej. "10 maderas" de Nova Lite) NO se compara con un conteo hecho en un recorte: se declara "no comparable".
- Emparejamiento uno a uno: cada objeto humano se empareja con a lo más una predicción y viceversa.
  · referencia con cajas/polígonos → IoU ≥ umbral, orden de mayor a menor IoU (como COCO).
  · referencia con centros (puntos) → la predicción debe contener el punto; emparejamiento máximo (caminos aumentantes).
- Diagnósticos: falso positivo, objeto omitido, máscara FUSIONADA (una predicción cubre ≥2 objetos humanos),
  objeto FRAGMENTADO (≥2 predicciones sobre el mismo objeto humano), detección de grupo (cajas que el propio
  modelo declara como zona/pila, no unidades: no se convierten en conteo).
"""
from __future__ import annotations

import numpy as np
import cv2

from . import anotaciones as AN
from . import conteos as CO
from . import predicciones as PR
from .db import DB

NIVEL_POR_FORMATO = {"nova_bedrock": "conteo", "observaciones": "conteo", "dino": "grupo", "sam": "unidad",
                     "yolo_json": "unidad", "faena": "unidad"}


# ------------------------------------------------------------------------------------------- geometría
def _forma(o: dict) -> tuple[str, object]:
    if o.get("poligono"):
        return "poligono", np.array(o["poligono"], dtype=np.float64)
    if o.get("bbox"):
        return "bbox", o["bbox"]
    return "punto", o["punto"]


def _mascara(o: dict, ventana: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = ventana
    m = np.zeros((y1 - y0, x1 - x0), np.uint8)
    t, g = _forma(o)
    if t == "poligono":
        cv2.fillPoly(m, [np.round(g - [x0, y0]).astype(np.int32)], 1)
    elif t == "bbox":
        a, b, c, d = g
        m[max(0, int(round(b - y0))):max(0, int(round(d - y0))), max(0, int(round(a - x0))):max(0, int(round(c - x0)))] = 1
    return m.astype(bool)


def _ventana(objs: list[dict]) -> tuple[int, int, int, int]:
    xs, ys = [], []
    for o in objs:
        b = o.get("bbox") or [o["punto"][0], o["punto"][1], o["punto"][0], o["punto"][1]]
        xs += [b[0], b[2]]; ys += [b[1], b[3]]
    return int(np.floor(min(xs))) - 1, int(np.floor(min(ys))) - 1, int(np.ceil(max(xs))) + 2, int(np.ceil(max(ys))) + 2


def contiene(pred: dict, punto) -> bool:
    x, y = punto
    if pred.get("poligono"):
        return cv2.pointPolygonTest(np.array(pred["poligono"], np.float32), (float(x), float(y)), False) >= 0
    a, b, c, d = pred["bbox"]
    return a <= x <= c and b <= y <= d


def centro(o: dict):
    if o.get("punto"):
        return o["punto"]
    b = o["bbox"]
    return [(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]


def dentro(region, p) -> bool:
    return region is None or (region[0] <= p[0] <= region[2] and region[1] <= p[1] <= region[3])


def _region_contiene(grande, chica) -> bool:
    if grande is None:
        return True
    if chica is None:
        return False
    return grande[0] <= chica[0] + 0.5 and grande[1] <= chica[1] + 0.5 and grande[2] >= chica[2] - 0.5 and grande[3] >= chica[3] - 0.5


def _emparejamiento_maximo(aristas: dict[int, list[int]]) -> dict[int, int]:
    """Emparejamiento bipartito máximo (Kuhn). aristas: pred -> [ref]. Devuelve ref -> pred."""
    ref_a_pred: dict[int, int] = {}

    def probar(p, vistos):
        for r in aristas.get(p, []):
            if r in vistos:
                continue
            vistos.add(r)
            if r not in ref_a_pred or probar(ref_a_pred[r], vistos):
                ref_a_pred[r] = p
                return True
        return False

    for p in aristas:
        probar(p, set())
    return ref_a_pred


def _redondear(x, n=4):
    return None if x is None else round(float(x), n)


# ------------------------------------------------------------------------------------------- comparación
def referencia(db: DB, imagen_id: str, conteo_id: int | None = None) -> dict | None:
    """Referencia humana: el conteo indicado o el último conteo no rechazado de la imagen."""
    cs = [c for c in CO.listar(db, imagen_id) if c["estado"] != "RECHAZADO"]
    if conteo_id:
        cs = [c for c in cs if c["id"] == conteo_id]
    if not cs:
        return None
    c = cs[-1]
    anots = [a for a in AN.listar(db, imagen_id, sesion_id=c["sesion_id"]) if a["clase_id"] == c["clase_id"]
             and dentro(c["region"], centro(a))]
    return {"conteo": c, "objetos": anots}


def comparar(db: DB, imagen_id: str, lote_id: str, conteo_id: int | None = None, umbral_iou: float = 0.5) -> dict:
    lote = next((l for l in PR.lotes(db, imagen_id) if l["id"] == lote_id), None)
    if not lote:
        raise KeyError(f"El lote {lote_id} no corresponde a la imagen {imagen_id}")
    nivel = NIVEL_POR_FORMATO.get(lote["formato"], "unidad")
    base = {"imagen_id": imagen_id, "lote": {"id": lote["id"], "modelo": lote["modelo"], "version": lote["version"],
                                             "formato": lote["formato"], "region": lote["region"], "nivel": nivel},
            "umbral_iou": umbral_iou}
    ref = referencia(db, imagen_id, conteo_id)
    if not ref:
        return {**base, "estado": "sin_referencia",
                "mensaje": "Aún no hay un conteo humano registrado para esta imagen. No se calcula ninguna métrica."}
    c = ref["conteo"]
    region = c["region"]
    gt_n = c["cantidad_visible_confirmada"]
    base["referencia"] = {"conteo_id": c["id"], "anotador": c["anotador"], "ciego": bool(c["ciego"]), "estado": c["estado"],
                          "clase_id": c["clase_id"], "clase_codigo": c["clase_codigo"], "region": region,
                          "cantidad_visible": gt_n, "cantidad_fisica": c["cantidad_fisica_confirmada"],
                          "objetos_marcados": len(ref["objetos"])}
    preds_todas = PR.listar(db, imagen_id, lote_id)
    preds_clase = [p for p in preds_todas if p["clase_id"] == c["clase_id"]]
    base["predicciones_lote"] = len(preds_todas)
    base["predicciones_de_la_clase"] = len(preds_clase)

    # ---- predicción de solo conteo (sin coordenadas)
    if nivel == "conteo":
        pred_n = sum(p["cantidad"] or 0 for p in preds_clase) if preds_clase else None
        etiquetas = [p["etiqueta"] for p in preds_clase]
        if region is not None:
            return {**base, "estado": "no_comparable", "prediccion_cantidad": pred_n, "etiquetas_modelo": etiquetas,
                    "mensaje": (f"El modelo dio una cantidad para la FOTO COMPLETA ({pred_n} «{', '.join(etiquetas)}»), pero el "
                                f"conteo humano es solo de la región {[round(v) for v in region]}. Son alcances distintos: "
                                "no se calcula error. Para evaluarlo hace falta un conteo humano de la foto completa.")}
        if pred_n is None:
            return {**base, "estado": "evaluado", "prediccion_cantidad": 0, "conteo": _error_conteo(0, gt_n),
                    "mensaje": "El modelo no mencionó esta clase: se toma como 0."}
        return {**base, "estado": "evaluado", "prediccion_cantidad": pred_n, "etiquetas_modelo": etiquetas,
                "conteo": _error_conteo(pred_n, gt_n),
                "nota": "Solo se evalúa el error de conteo: el modelo no entrega coordenadas (no hay IoU ni emparejamiento)."}

    # ---- predicciones con geometría: alcance
    if lote["region"] is not None and not _region_contiene(lote["region"], region):
        return {**base, "estado": "no_comparable",
                "mensaje": f"Las predicciones cubren solo {lote['region']} y el conteo humano {region or 'la foto completa'}: "
                           "la zona humana no está contenida en la del modelo."}
    preds = [p for p in preds_clase if dentro(region, centro(p))]
    fuera = len(preds_clase) - len(preds)
    gts = ref["objetos"]

    # ---- cajas de grupo (detector de zonas): no son unidades
    if nivel == "grupo":
        cajas = []
        for p in preds_clase:
            dentro_caja = [g["id"] for g in gts if contiene(p, centro(g))]
            cajas.append({"prediccion_id": p["id"], "etiqueta": p["etiqueta"], "score": p["score"], "bbox": p["bbox"],
                          "objetos_humanos_dentro": len(dentro_caja)})
        cubiertos = {g["id"] for g in gts if any(contiene(p, centro(g)) for p in preds_clase)}
        return {**base, "estado": "evaluado_como_grupo", "cajas": cajas,
                "cobertura": {"objetos_humanos": len(gts), "cubiertos_por_alguna_caja": len(cubiertos),
                              "fraccion": _redondear(len(cubiertos) / len(gts)) if gts else None},
                "nota": "Este detector entrega zonas o pilas, no unidades (Codex: «No contabilizar recuadros como unidades»). "
                        "No se calcula conteo, precisión ni exhaustividad por unidad; solo si las cajas cubren los objetos contados."}

    # ---- unidades: emparejamiento uno a uno
    puntos = bool(gts) and all(_forma(g)[0] == "punto" for g in gts)
    pares, iou_pares = [], {}
    if gts and preds:
        if puntos:
            aristas = {i: [j for j, g in enumerate(gts) if contiene(p, g["punto"])] for i, p in enumerate(preds)}
            emp = _emparejamiento_maximo(aristas)
            pares = [(p, r) for r, p in emp.items()]
        else:
            v = _ventana(gts + preds)
            mg = [_mascara(g, v) for g in gts]
            mp = [_mascara(p, v) for p in preds]
            cand = []
            for i, a in enumerate(mp):
                for j, b in enumerate(mg):
                    u = (a | b).sum()
                    iou = (a & b).sum() / u if u else 0.0
                    iou_pares[(i, j)] = iou
                    if iou >= umbral_iou:
                        cand.append((iou, i, j))
            usados_p, usados_g = set(), set()
            for iou, i, j in sorted(cand, reverse=True):
                if i not in usados_p and j not in usados_g:
                    usados_p.add(i); usados_g.add(j); pares.append((i, j))
    emp_p = {i for i, _ in pares}
    emp_g = {j for _, j in pares}

    # diagnósticos
    def cubre(i, j):
        g = gts[j]
        if _forma(g)[0] == "punto":
            return contiene(preds[i], g["punto"])
        v = _ventana([g, preds[i]])
        mg, mp = _mascara(g, v), _mascara(preds[i], v)
        return mg.sum() > 0 and (mg & mp).sum() / mg.sum() >= 0.5

    rel = {(i, j) for i in range(len(preds)) for j in range(len(gts)) if cubre(i, j)}
    fusionadas = [{"prediccion_id": preds[i]["id"], "objetos_humanos": [gts[j]["id"] for j in range(len(gts)) if (i, j) in rel]}
                  for i in range(len(preds)) if sum(1 for j in range(len(gts)) if (i, j) in rel) >= 2]
    fragmentados = [{"objeto_humano_id": gts[j]["id"], "predicciones": [preds[i]["id"] for i in range(len(preds)) if (i, j) in rel]}
                    for j in range(len(gts)) if sum(1 for i in range(len(preds)) if (i, j) in rel) >= 2]
    fp = [preds[i]["id"] for i in range(len(preds)) if i not in emp_p]
    fn = [gts[j]["id"] for j in range(len(gts)) if j not in emp_g]
    tp = len(pares)
    pred_n = len(preds)

    metricas = {"tp": tp, "fp": len(fp), "fn": len(fn)}
    if gts:
        metricas["precision"] = _redondear(tp / pred_n) if pred_n else None
        metricas["exhaustividad"] = _redondear(tp / len(gts))
        p_, r_ = metricas["precision"], metricas["exhaustividad"]
        metricas["f1"] = _redondear(2 * p_ * r_ / (p_ + r_)) if p_ and r_ else (0.0 if pred_n else None)
        if not puntos and pares:
            metricas["iou_medio_emparejados"] = _redondear(np.mean([iou_pares[(i, j)] for i, j in pares]))
        elif puntos:
            metricas["iou_medio_emparejados"] = None
            metricas["nota_iou"] = "La referencia humana son centros (puntos): no hay IoU, el emparejamiento es por contención."
    else:
        metricas["precision"] = metricas["exhaustividad"] = metricas["f1"] = None
        metricas["nota"] = ("No hay objetos humanos marcados en la región: precisión y exhaustividad no se calculan "
                            "(solo el error de conteo).")
    return {**base, "estado": "evaluado", "tipo_referencia": "centros" if puntos else "geometrias",
            "predicciones_en_region": pred_n, "predicciones_fuera_de_region": fuera,
            "metricas": metricas, "conteo": _error_conteo(pred_n, gt_n),
            "conteo_marcado": _error_conteo(pred_n, len(gts)) if len(gts) != gt_n else None,
            "emparejados": [{"prediccion_id": preds[i]["id"], "objeto_humano_id": gts[j]["id"],
                             "iou": _redondear(iou_pares.get((i, j)))} for i, j in pares],
            "falsos_positivos": fp, "omitidos": fn, "fusionadas": fusionadas, "fragmentados": fragmentados}


def _error_conteo(pred: int, gt: int | None) -> dict | None:
    if gt is None:
        return None
    e = pred - gt
    return {"prediccion": pred, "referencia": gt, "error": e, "error_absoluto": abs(e),
            "error_relativo": _redondear(abs(e) / gt) if gt else None,
            "exacto": e == 0, "nota": None if gt else "Referencia 0: el error relativo no está definido; se informa el absoluto."}
