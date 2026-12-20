"""Datos de la Obra Corinto y cálculos del recorrido. Funciones puras: el LLM nunca calcula.

Lee datos/materiales.csv, datos/partidas.csv, datos/material_partida.csv y datos/gantt.csv (raíz del repositorio).
- plan(): partidas activas del día o de la semana según la Gantt, con sus materiales y lo comprado por OC.
- consolidar(): junta las observaciones de visión de todos los fotogramas sin sumar tomas repetidas.
- informe(): por partida activa, si cada material está, cuánto se contó y cuánto se compró, con evidencia.
"""
from __future__ import annotations

import csv
import os
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

DATOS = Path(os.environ.get("FAENA_DATOS_OBRA", Path(__file__).resolve().parents[3] / "datos"))

# Vocabulario visual cerrado. La visión solo puede responder una de estas familias (o "otro_material").
# Una cámara no distingue medidas ni marcas, por eso se identifica la familia y no el código exacto.
FAMILIAS = {
    "pino": "tablas o tiras de madera de pino bruto",
    "hormigon": "hormigón fresco, camión mixer u hormigón recién vaciado",
    "tineta_pintura": "tinetas o baldes de pintura anticorrosiva",
    "malla_sombra": "rollo de malla sombra (raschel) negra",
    "arido_granel": "acopio a granel de áridos, bolón, base estabilizada o material integral",
    "plancha_acero": "plancha lisa de acero (fierro) laminado",
    "perfil_acero": "perfiles de acero: ángulos, costaneras o tubos cuadrados, en tiras",
    "pernos_tuercas_golillas": "pernos, tuercas o golillas galvanizadas (sueltos o en cajas)",
    "separadores": "separadores rueda plásticos para enfierradura (bolsas)",
    "malla_acma": "malla electrosoldada tipo ACMA (paneles de barras soldadas)",
    "sacos": "sacos de cemento, mortero o grout (lee la etiqueta si se ve y anótala en detalle)",
    "ladrillo": "ladrillos de arcilla",
    "fitting_pvc": "fittings o coplas de PVC sanitario",
}
OTRO = "otro_material"
# Materiales comunes que NO están en el catálogo de la obra. Se nombran aparte para que la visión no los fuerce a
# una familia del catálogo (por ejemplo, planchas de yeso-cartón confundidas con planchas de acero).
DISTRACTORES = {
    "plancha_yeso_fibrocemento": "planchas de yeso-cartón, fibrocemento u OSB apiladas",
    "tubo_pvc": "tubos de PVC u otras cañerías largas (no fittings)",
    "madera_elaborada": "madera elaborada, terciado, tableros o pallets",
    "fierro_barras": "barras de fierro estriado para hormigón armado (enfierradura), sueltas o en paquetes amarrados",
    "bloque_hormigon": "bloques de hormigón o adoquines",
    "bidon_plastico": "bidones o baldes plásticos de aditivos o líquidos (no tinetas de pintura)",
}

_PREFIJOS = [("PINO", "pino"), ("ANTICORROSIVO", "tineta_pintura"), ("MALLA SOMBRA", "malla_sombra"),
             ("INTEGRAL", "arido_granel"), ("BASE ESTABILIZADA", "arido_granel"), ("ARIDOS", "arido_granel"),
             ("PLANCHA FIERRO", "plancha_acero"), ("PERFIL DE ACERO", "perfil_acero"),
             ("PERNOS", "pernos_tuercas_golillas"), ("TUERCA", "pernos_tuercas_golillas"),
             ("GOLILLA", "pernos_tuercas_golillas"), ("SEPARADORES", "separadores"), ("MALLA ACMA", "malla_acma"),
             ("CEMENTO", "sacos"), ("MORTERO", "sacos"), ("LADRILLO", "ladrillo"),
             ("FITTING", "fitting_pvc"), ("GN", "hormigon"), ("HF", "hormigon"), ("GB", "hormigon")]
# Unidades que una foto no puede contar (granel o peso): nunca se informa una cantidad contada.
NO_CONTABLES = {"M3", "KG"}
CONFIANZA_MIN = 0.7   # bajo esto, lo visto queda "Revisar"


def familia_de(producto: str) -> str | None:
    p = producto.strip().upper()
    for prefijo, fam in _PREFIJOS:
        if p.startswith(prefijo):
            return fam
    return None


def _leer(nombre: str, carpeta: Path) -> list[dict]:
    with (carpeta / f"{nombre}.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=4)
def cargar(carpeta: Path = DATOS) -> dict:
    return {n: _leer(n, carpeta) for n in ("materiales", "partidas", "material_partida", "gantt")}


def plan(fecha: str, semana: bool = True, datos: dict | None = None) -> dict:
    """Partidas activas entre lunes y domingo de la semana de `fecha` (o solo ese día), según la Gantt."""
    d = datos or cargar()
    dia = date.fromisoformat(fecha)
    desde = dia - timedelta(days=dia.weekday()) if semana else dia
    hasta = desde + timedelta(days=6) if semana else dia
    materiales = {m["codigo"]: m for m in d["materiales"]}
    nombres = {p["item"]: p["partida"] for p in d["partidas"]}
    comprado: dict[tuple, dict] = defaultdict(lambda: defaultdict(Decimal))
    for r in d["material_partida"]:
        comprado[(r["item_partida"], r["codigo"])][r["oc"] or "sin OC"] += Decimal(r["cantidad"] or 0)
    partidas = []
    for g in d["gantt"]:
        if g["inicio"] > hasta.isoformat() or g["fin"] < desde.isoformat():
            continue
        mats = []
        for (item, codigo), ocs in comprado.items():
            if item != g["item"]:
                continue
            m = materiales[codigo]
            mats.append({"codigo": codigo, "material": f'{m["producto"]} {m["comentario"]}'.strip(),
                         "familia": familia_de(m["producto"]), "unidad": m["unidad"],
                         "comprado": _num(sum(ocs.values())), "oc": sorted(ocs)})
        partidas.append({"item": g["item"], "partida": nombres.get(g["item"], g["partida"]).strip(),
                         "inicio": g["inicio"], "fin": g["fin"], "materiales": sorted(mats, key=lambda x: x["codigo"])})
    return {"desde": desde.isoformat(), "hasta": hasta.isoformat(), "partidas": partidas}


def _num(x: Decimal):
    return int(x) if x == int(x) else float(x)


def validar_observacion(o: dict) -> dict | None:
    """Deja solo observaciones bien formadas del vocabulario cerrado. Lo demás se descarta (no se adivina)."""
    fam = o.get("familia")
    if fam not in FAMILIAS and fam not in DISTRACTORES and fam != OTRO:
        return None
    try:
        conf = float(o.get("confianza"))
    except (TypeError, ValueError):
        return None
    if not 0 <= conf <= 1:
        return None
    cant = o.get("cantidad")
    if cant is not None and (isinstance(cant, bool) or not isinstance(cant, (int, float)) or not 0 < cant <= 100000):
        cant = None
    desc = str(o.get("evidencia") or "").strip()
    if not desc:
        return None
    if fam == OTRO and len(str(o.get("detalle") or "").strip()) < 4:
        return None     # "otro" sin decir qué es no sirve: suele ser mobiliario o ruido de una foto vacía
    return {"familia": fam, "cantidad": int(cant) if cant is not None else None, "confianza": round(conf, 2),
            "evidencia": desc[:200], "cantidad_aproximada": bool(o.get("cantidad_aproximada", True)),
            "detalle": str(o.get("detalle") or "")[:120], "conteo": str(o.get("conteo") or "")[:120]}


def conteo_consenso(estimaciones: dict) -> dict:
    """Mediana de los conteos independientes (visión, conteo razonado, cajas). Ignora los vacíos y los ≤ 0.
    Dudoso si hay un solo conteo, o si el mayor supera en más de 1,5 veces al menor (los modelos no coinciden)."""
    v = sorted(int(x) for x in estimaciones.values() if isinstance(x, (int, float)) and not isinstance(x, bool) and x > 0)
    if not v:
        return {"cantidad": None, "dudoso": False}
    n = len(v)
    med = v[n // 2] if n % 2 else round((v[n // 2 - 1] + v[n // 2]) / 2)
    return {"cantidad": med, "dudoso": n < 2 or v[-1] > 1.5 * v[0]}


def consolidar(fotogramas: list[dict]) -> dict:
    """fotogramas: [{"indice", "segundo", "observaciones": [...], "verificaciones": {familia: {...}}}].
    Por familia se toma la MEJOR vista única (máximo de un solo fotograma): nunca se suman tomas, porque el mismo
    acopio aparece en varias. Puede quedarse corto si el material está repartido en acopios distintos."""
    res: dict[str, dict] = {}
    for f in fotogramas:
        verif = f.get("verificaciones", {})
        for o in f.get("observaciones", []):
            fam = o["familia"]
            v = verif.get(fam)
            if v is not None and not v.get("presente"):
                continue        # la segunda opinión dijo que no está en ese fotograma: se descarta
            conf = max(o["confianza"], v.get("confianza", 0) if v else 0)
            cant = v.get("cantidad") if v and v.get("cantidad") is not None else o["cantidad"]
            r = res.setdefault(fam, {"familia": fam, "fotogramas": [], "mejor": None, "confianza": 0.0,
                                      "verificado": False, "detalles": []})
            r["fotogramas"].append(f["indice"])
            r["verificado"] = r["verificado"] or v is not None
            if o.get("detalle") and o["detalle"] not in r["detalles"]:
                r["detalles"].append(o["detalle"])
            candidato = {"indice": f["indice"], "segundo": f.get("segundo"), "cantidad": cant,
                         "confianza": conf, "evidencia": o["evidencia"],
                         "conteo_dudoso": bool(v and v.get("conteo_dudoso"))}
            m = r["mejor"]
            if m is None or (cant or 0, conf) > (m["cantidad"] or 0, m["confianza"]):
                r["mejor"] = candidato
            r["confianza"] = max(r["confianza"], conf)
    return res


def informe(plan_obra: dict, consolidado: dict) -> dict:
    """Resultado por partida activa. Estados: Está · Revisar · No observado. Nunca rellena con el catálogo."""
    filas = []
    esperadas = set()
    # Si una familia corresponde a varios materiales esperados (en cualquier partida activa), la cámara no puede
    # decir cuál es: se marca "tipo por confirmar" y no se reparte la cantidad.
    fams = [m["familia"] for p in plan_obra["partidas"] for m in p["materiales"]]
    for p in plan_obra["partidas"]:
        for m in p["materiales"]:
            fam = m["familia"]
            esperadas.add(fam)
            c = consolidado.get(fam)
            fila = {"item": p["item"], "partida": p["partida"], "codigo": m["codigo"], "material": m["material"],
                    "unidad": m["unidad"], "comprado": m["comprado"], "oc": m["oc"],
                    "estado": "No observado", "contado": None, "evidencia": None, "nota": ""}
            if c:
                mejor = c["mejor"]
                fila["evidencia"] = mejor
                fila["estado"] = "Está" if c["confianza"] >= CONFIANZA_MIN else "Revisar"
                compartida = fams.count(fam) > 1
                if m["unidad"] in NO_CONTABLES:
                    fila["nota"] = f"Se mide en {m['unidad']}: la foto confirma presencia, no cantidad."
                elif compartida:
                    fila["nota"] = (f"Hay {fams.count(fam)} materiales esperados de esta familia y la cámara no los distingue; "
                                    f"cantidad vista para la familia: {mejor['cantidad'] if mejor['cantidad'] is not None else 'sin contar'}.")
                    if fila["estado"] == "Está":
                        fila["estado"] = "Está · tipo por confirmar"
                else:
                    fila["contado"] = mejor["cantidad"]
                    if mejor["cantidad"] is None:
                        fila["nota"] = "Se ve, pero no se pudo contar."
                    elif mejor.get("conteo_dudoso"):
                        fila["nota"] = "Cantidad aproximada: los conteos de la IA no coinciden; contar a mano."
                if fam == "sacos":
                    fila["nota"] = (fila["nota"] + " " if fila["nota"] else "") + \
                        "La cámara ve sacos; confirmar en la etiqueta que sean de este material."
            elif fam is None:
                fila["estado"], fila["nota"] = "Revisar", "Material sin familia visual definida."
            filas.append(fila)
    fuera = [{"familia": k, "descripcion": FAMILIAS.get(k) or DISTRACTORES.get(k, "material fuera del catálogo"), "detalles": v["detalles"],
              "evidencia": v["mejor"], "confianza": v["confianza"]}
             for k, v in consolidado.items() if k not in esperadas and k != OTRO]   # "otro" no es accionable
    resumen = {e: sum(1 for f in filas if f["estado"].startswith(e)) for e in ("Está", "Revisar", "No observado")}
    return {"desde": plan_obra["desde"], "hasta": plan_obra["hasta"], "filas": filas,
            "no_planificado": fuera, "resumen": resumen}
