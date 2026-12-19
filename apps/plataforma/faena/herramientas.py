"""
Herramientas del agente FAENA AI.

Cada herramienta:
- recibe entradas estructuradas (esquema JSON, usado también para el tool calling del LLM);
- consulta o modifica la base de datos con reglas determinísticas;
- devuelve un dict con los IDs consultados;
- queda registrada en el registro de eventos encadenado (eventos.py).
"""
from __future__ import annotations

import difflib
import json
import unicodedata
from dataclasses import dataclass
from datetime import date

from . import dominio as D
from .db import DB
from .eventos import registrar

ESTADOS_PENDIENTES = ("confirmada", "validada", "reservada", "reservada_parcial", "en_cotizacion", "por_comprar",
                      "en_orden_compra", "recibida_parcial", "recibida_total")


@dataclass
class Ctx:
    db: DB
    actor: str = "agente"
    sesion: str = ""
    usuario: str = ""


class ErrorHerramienta(Exception):
    pass


# =============================================================================================
# Utilidades de lectura
# =============================================================================================
def norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower().replace("×", " x ")).encode("ascii", "ignore").decode()
    return " ".join(t.replace("\"", " pulgadas ").replace("”", " pulgadas ").split())


def _parece_fecha(m) -> bool:
    d, mes, a = m.group(1), m.group(2), m.group(3)
    return d.isdigit() and mes.isdigit() and a.isdigit() and int(d) <= 31 and int(mes) <= 12 and len(a) in (2, 4)


def norm_medidas(t: str) -> str:
    """Unifica cómo se escriben las medidas en obra: '100 x 100 x 3', '100/100/3', '100*100*3', '100 por 100 por 3'
    → '100x100x3'. Las fracciones de dos términos (3/4, 1/2) y las fechas no se tocan."""
    import re
    num = r"\d+(?:[.,]\d+)?"
    t = re.sub(rf"\b({num})\s*/\s*({num})\s*/\s*({num})(?:\s*/\s*({num}))?\b(?!\s*/)",
               lambda m: m.group(0) if _parece_fecha(m) else "x".join(g for g in m.groups() if g), t)
    return re.sub(r"(\d)\s*(?:x|\*|por)\s*(?=\d)", r"\1x", t)


def stock_fisico(db: DB, material: str) -> float:
    r = db.uno("SELECT COALESCE(SUM(CASE WHEN tipo IN ('ingreso','recepcion','ajuste_pos','devolucion') THEN cantidad "
               "WHEN tipo IN ('salida','ajuste_neg') THEN -cantidad ELSE 0 END),0) s FROM movimientos WHERE material=?", (material,))
    return float(r["s"])


def stock_reservado(db: DB, material: str, excluir_partida: str | None = None) -> float:
    sql = "SELECT COALESCE(SUM(cantidad),0) s FROM reservas WHERE material=? AND estado='activa'"
    params: list = [material]
    if excluir_partida:
        sql += " AND partida<>?"
        params.append(excluir_partida)
    return float(db.uno(sql, params)["s"])


def oc_pendientes(db: DB, material: str) -> list[dict]:
    return db.q("SELECT o.id, o.proveedor_id, o.fecha_entrega, o.confirmada, o.estado, l.cantidad, l.recibida, l.partida "
                "FROM oc_lineas l JOIN ordenes_compra o ON o.id=l.oc_id "
                "WHERE l.material=? AND o.estado IN ('emitida','recibida_parcial') AND l.cantidad>l.recibida", (material,))


def material(db: DB, codigo: str) -> dict:
    m = db.uno("SELECT * FROM materiales WHERE codigo=?", (codigo,))
    if not m:
        raise ErrorHerramienta(f"Material {codigo} no existe en el catálogo de la obra.")
    return m


def partida(db: DB, codigo: str) -> dict:
    p = db.uno("SELECT * FROM partidas WHERE codigo=?", (codigo,))
    if not p:
        raise ErrorHerramienta(f"Partida {codigo} no existe en el itemizado de la obra.")
    return p


def proveedor(db: DB, pid: str) -> dict:
    p = db.uno("SELECT * FROM proveedores WHERE id=?", (pid,))
    if not p:
        raise ErrorHerramienta(f"Proveedor {pid} no está en el maestro de la obra.")
    return p


def siguiente_id(db: DB, tabla: str, prefijo: str, ancho: int = 4) -> str:
    filas = db.q(f"SELECT id FROM {tabla} WHERE id LIKE ?", (prefijo + "-%",))
    n = max([int(f["id"].split("-")[1]) for f in filas] or [0]) + 1
    return f"{prefijo}-{n:0{ancho}d}"


def crear_alerta(db: DB, severidad: str, tipo: str, detalle: str, accion: str, entidad: str, clave: str,
                 origen: str = "monitor", costo: float = 0, evidencia: list | None = None) -> int | None:
    """Crea una alerta si no existe otra abierta con la misma clave. Devuelve el id o None."""
    existe = db.uno("SELECT id, estado FROM alertas WHERE clave=?", (clave,))
    if existe:
        return None
    return db.ejecutar("INSERT INTO alertas (fecha,severidad,tipo,detalle,accion,entidad,estado,clave,origen,costo,evidencia) "
                       "VALUES (?,?,?,?,?,?,'abierta',?,?,?,?)",
                       (db.hoy().isoformat(), severidad, tipo, detalle, accion, entidad, clave, origen, costo,
                        json.dumps(evidencia or [])))


def crear_autorizacion(db: DB, tipo: str, nivel: str, titulo: str, detalle: str, payload: dict,
                       solicitado_por: str, aprobador_rol: str, estado: str = "pendiente", resuelto_por: str | None = None) -> int:
    return db.ejecutar("INSERT INTO autorizaciones (fecha,tipo,nivel,titulo,detalle,payload,estado,solicitado_por,aprobador_rol,"
                       "resuelto_por,resuelto_en) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (db.hoy().isoformat(), tipo, nivel, titulo, detalle, json.dumps(payload, ensure_ascii=False, default=str),
                        estado, solicitado_por, aprobador_rol, resuelto_por, db.hoy().isoformat() if resuelto_por else None))


# =============================================================================================
# Herramientas
# =============================================================================================
def get_project_context(ctx: Ctx) -> dict:
    db = ctx.db
    return {
        "obra": db.get_config("obra"), "hoy": db.hoy().isoformat(), "politica": db.politica(),
        "partidas": db.q("SELECT codigo, nombre, estado, requiere_suministro, zona FROM partidas"),
        "usuarios": db.q("SELECT id, nombre, rol, partida_habitual FROM usuarios"),
        "ids_consultados": ["obra:OBRA-001"],
    }


def search_material_catalog(ctx: Ctx, texto: str, max_resultados: int = 3) -> dict:
    import re
    t = norm_medidas(norm(texto))
    nums_texto = set(re.findall(r"\d+", t))
    dims_texto = set(re.findall(r"\d+(?:x\d+)+", t))
    candidatos = []
    for m in ctx.db.q("SELECT codigo, nombre, unidad, sinonimos FROM materiales"):
        sinon = [norm_medidas(norm(s)) for s in json.loads(m["sinonimos"])] + [norm_medidas(norm(m["nombre"]))]
        exacto = max((len(s) for s in sinon if s and f" {s} " in f" {t} "), default=0)
        difuso = max(difflib.SequenceMatcher(None, t, s).ratio() for s in sinon)
        # Los números de la especificación (11 mm, 3", Ø10) desempatan entre materiales parecidos
        nums_mat = set(re.findall(r"\d+", " ".join(sinon)))
        bonus = 0.5 * len(nums_texto & nums_mat) if (exacto or difuso > 0.6) else 0
        # Una medida completa (100x100x3) que coincide pesa más que números sueltos; si no coincide, descarta
        dims_mat = set(re.findall(r"\d+(?:x\d+)+", " ".join(sinon)))
        if dims_texto and dims_mat:
            bonus += 1.0 if dims_texto & dims_mat else -1.0
        puntaje = ((1.0 + exacto / 100) if exacto else difuso * 0.9) + bonus
        candidatos.append({"codigo": m["codigo"], "nombre": m["nombre"], "unidad": m["unidad"], "puntaje": round(puntaje, 3)})
    candidatos.sort(key=lambda c: -c["puntaje"])
    top = [c for c in candidatos[:max_resultados] if c["puntaje"] >= 0.55]
    return {"texto": texto, "candidatos": top, "ambiguo": len(top) > 1 and top[0]["puntaje"] < 1.0 and
            top[0]["puntaje"] - top[1]["puntaje"] < 0.05, "ids_consultados": [c["codigo"] for c in top]}


def validate_work_item(ctx: Ctx, partida_codigo: str, material_codigo: str | None = None, cantidad: float = 0) -> dict:
    db = ctx.db
    p = partida(db, partida_codigo)
    r = {"partida": p["codigo"], "nombre": p["nombre"], "estado": p["estado"], "requiere_suministro": bool(p["requiere_suministro"]),
         "valida_para_suministro": bool(p["requiere_suministro"]) and p["estado"] != "terminada", "ids_consultados": [p["codigo"]]}
    if p["estado"] == "terminada":
        r["advertencia"] = f"La partida {p['codigo']} figura terminada el {D.fecha_cl(p['fecha_termino'])}."
    if not p["requiere_suministro"]:
        r["advertencia"] = f"La partida {p['codigo']} no requiere suministro: {p['justificacion_sin_suministro']}"
    if material_codigo:
        m = db.uno("SELECT * FROM matriz WHERE material=? AND partida=?", (material_codigo, partida_codigo))
        r["material_en_matriz"] = bool(m)
        if m:
            acum = db.uno("SELECT COALESCE(SUM(cantidad),0) s FROM solicitud_lineas WHERE material=? AND partida=? AND estado NOT IN "
                          "('anulada','rechazada','fusionada')", (material_codigo, partida_codigo))["s"]
            r["control_matriz"] = D.control_matriz(acum, cantidad, m["cantidad_presupuestada"], m["perdida"])
        r["ids_consultados"].append(material_codigo)
    return r


def check_available_stock(ctx: Ctx, material_codigo: str, fecha_requerida: str, partida_codigo: str | None = None) -> dict:
    db = ctx.db
    m = material(db, material_codigo)
    ocs = oc_pendientes(db, material_codigo)
    pend = [(o["cantidad"] - o["recibida"], date.fromisoformat(o["fecha_entrega"]) if o["confirmada"] and o["fecha_entrega"] else None)
            for o in ocs]
    fisico = stock_fisico(db, material_codigo)
    reservado = stock_reservado(db, material_codigo)
    r = D.disponible_neto(fisico, reservado, pend, date.fromisoformat(fecha_requerida))
    r.update({"material": material_codigo, "nombre": m["nombre"], "unidad": m["unidad"],
              "reservas": db.q("SELECT partida, cantidad FROM reservas WHERE material=? AND estado='activa'", (material_codigo,)),
              "ordenes_pendientes": ocs, "nota": "Las cotizaciones no cuentan como stock.",
              "ids_consultados": [material_codigo] + [o["id"] for o in ocs]})
    return r


def check_pending_orders(ctx: Ctx, material_codigo: str) -> dict:
    db = ctx.db
    ocs = oc_pendientes(db, material_codigo)
    lineas = db.q("SELECT l.id, l.solicitud_id, l.cantidad, l.fecha_requerida, l.partida, l.estado, s.solicitante "
                  "FROM solicitud_lineas l JOIN solicitudes s ON s.id=l.solicitud_id WHERE l.material=? AND l.estado IN (%s)"
                  % ",".join("?" * len(ESTADOS_PENDIENTES)), (material_codigo, *ESTADOS_PENDIENTES))
    cots = db.q("SELECT c.id, c.proveedor_id, c.vigencia, c.estado, cl.cantidad, cl.precio FROM cotizaciones c "
                "JOIN cotizacion_lineas cl ON cl.cotizacion_id=c.id WHERE cl.material=? AND c.estado='recibida'", (material_codigo,))
    return {"material": material_codigo, "ordenes_compra": ocs, "solicitudes_abiertas": lineas, "cotizaciones": cots,
            "ids_consultados": [o["id"] for o in ocs] + [l["solicitud_id"] for l in lineas] + [c["id"] for c in cots]}


def detect_duplicate_requests(ctx: Ctx, material_codigo: str, partida_codigo: str, cantidad: float, fecha_requerida: str) -> dict:
    db = ctx.db
    ventana = db.politica().get("ventana_duplicados_dias", 7)
    fr = date.fromisoformat(fecha_requerida)
    previas = db.q("SELECT l.*, s.solicitante, s.fecha AS fecha_solicitud FROM solicitud_lineas l JOIN solicitudes s ON s.id=l.solicitud_id "
                   "WHERE l.material=? AND l.partida=? AND l.estado IN (%s)" % ",".join("?" * len(ESTADOS_PENDIENTES)),
                   (material_codigo, partida_codigo, *ESTADOS_PENDIENTES))
    cercanas = [p for p in previas if abs((date.fromisoformat(p["fecha_requerida"]) - fr).days) <= ventana]
    pendiente = sum(p["cantidad"] for p in cercanas)
    dias = min([abs((date.fromisoformat(p["fecha_requerida"]) - fr).days) for p in cercanas] or [999])
    c = D.clasificar_duplicado(cantidad, pendiente, True, dias, bool(cercanas), ventana)
    return {**c, "material": material_codigo, "partida": partida_codigo, "cantidad_nueva": cantidad, "pendiente_previa": pendiente,
            "solicitudes_previas": [{"solicitud": p["solicitud_id"], "linea": p["id"], "cantidad": p["cantidad"], "estado": p["estado"],
                                     "solicitante": p["solicitante"], "fecha_requerida": p["fecha_requerida"]} for p in cercanas],
            "ids_consultados": sorted({p["solicitud_id"] for p in cercanas})}


def create_material_request(ctx: Ctx, solicitante: str, partida_codigo: str, lineas: list[dict], texto_original: str = "",
                            prioridad: str = "normal") -> dict:
    """Registra una solicitud. Por seguridad vuelve a revisar duplicados (no confía en el llamador)."""
    db = ctx.db
    p = partida(db, partida_codigo)
    if not p["requiere_suministro"]:
        raise ErrorHerramienta(f"La partida {partida_codigo} no requiere suministro de materiales.")
    sid = siguiente_id(db, "solicitudes", "SOL")
    creadas, omitidas = [], []
    db.ejecutar("INSERT INTO solicitudes VALUES (?,?,?,?,?,?,?,0)",
                (sid, db.hoy().isoformat(), solicitante, partida_codigo, texto_original, "confirmada", prioridad))
    for ln in lineas:
        material(db, ln["material"])
        dup = detect_duplicate_requests(ctx, ln["material"], partida_codigo, float(ln["cantidad"]), ln["fecha_requerida"])
        if dup["clasificacion"] == "DUPLICADO":
            omitidas.append({"material": ln["material"], "motivo": "duplicado", "previas": dup["solicitudes_previas"]})
            continue
        q = dup["cantidad_a_procesar"]
        lid = db.ejecutar("INSERT INTO solicitud_lineas (solicitud_id,material,cantidad,fecha_requerida,partida,estado,clasificacion) "
                          "VALUES (?,?,?,?,?,'confirmada',?)", (sid, ln["material"], q, ln["fecha_requerida"], partida_codigo,
                                                                 dup["clasificacion"]))
        creadas.append({"linea_id": lid, "material": ln["material"], "cantidad": q, "clasificacion": dup["clasificacion"],
                        "fecha_requerida": ln["fecha_requerida"]})
    if not creadas:
        db.ejecutar("UPDATE solicitudes SET estado='fusionada' WHERE id=?", (sid,))
    return {"solicitud_id": sid, "lineas": creadas, "omitidas": omitidas, "ids_consultados": [sid]}


def reserve_stock(ctx: Ctx, linea_id: int) -> dict:
    db = ctx.db
    ln = db.uno("SELECT * FROM solicitud_lineas WHERE id=?", (linea_id,))
    if not ln:
        raise ErrorHerramienta(f"Línea {linea_id} no existe.")
    libre = max(0.0, stock_fisico(db, ln["material"]) - stock_reservado(db, ln["material"]))
    q = min(libre, ln["cantidad"] - ln["cantidad_reservada"])
    if q > 0:
        db.ejecutar("INSERT INTO reservas (material,partida,cantidad,linea_id,estado,fecha) VALUES (?,?,?,?, 'activa', ?)",
                    (ln["material"], ln["partida"], q, linea_id, db.hoy().isoformat()))
    reservada = ln["cantidad_reservada"] + q
    comprar = D.cantidad_a_comprar(ln["cantidad"], reservada)
    estado = "reservada" if comprar == 0 else ("reservada_parcial" if reservada > 0 else "por_comprar")
    db.ejecutar("UPDATE solicitud_lineas SET cantidad_reservada=?, cantidad_comprar=?, estado=? WHERE id=?",
                (reservada, comprar, estado, linea_id))
    return {"linea_id": linea_id, "material": ln["material"], "reservado_ahora": q, "reservado_total": reservada,
            "por_comprar": comprar, "estado": estado, "ids_consultados": [ln["solicitud_id"], ln["material"]]}


def _datos_optimizacion(db: DB, lineas: list[dict], excluir: list[str]):
    obra = db.get_config("obra")
    mats = [ln["material"] for ln in lineas]
    ofertas, provs = [], {}
    for pm in db.q("SELECT pm.*, p.* FROM prov_mat pm JOIN proveedores p ON p.id=pm.proveedor_id WHERE pm.material IN (%s)"
                   % ",".join("?" * len(mats)), mats):
        if pm["proveedor_id"] in excluir:
            continue
        ofertas.append(D.Oferta(pm["proveedor_id"], pm["material"], pm["precio"], pm["plazo_dias"], pm["capacidad"]))
        provs[pm["proveedor_id"]] = D.DatosProveedor(
            pm["proveedor_id"], pm["razon_social"], D.distancia_km(obra["lat"], obra["lon"], pm["lat"], pm["lon"]),
            pm["flete_fijo"], pm["flete_km"], pm["despacho_gratis_desde"], pm["cumplimiento"])
    return ofertas, list(provs.values())


def optimize_supplier_selection(ctx: Ctx, lineas: list[dict], fecha_requerida: str, excluir_proveedores: list[str] | None = None) -> dict:
    """Elige la combinación de proveedores de menor costo total puesto en obra que cumple el plazo."""
    db = ctx.db
    pol = db.politica()
    ls = [D.Linea(ln["material"], float(ln["cantidad"])) for ln in lineas if float(ln["cantidad"]) > 0]
    if not ls:
        return {"factible": True, "nada_que_comprar": True, "ids_consultados": []}
    ofertas, provs = _datos_optimizacion(db, lineas, excluir_proveedores or [])
    fr, hoy = date.fromisoformat(fecha_requerida), db.hoy()
    r = D.optimizar_seleccion(ls, ofertas, provs, fr, hoy, pol.get("dias_aprobacion_politica", 0))
    if r["factible"]:
        neto = sum(d["neto"] for d in r["detalle_por_proveedor"].values())
        if neto >= pol.get("umbral_oc_automatica_clp", 1e12):   # requerirá aprobación humana: se suma ese tiempo
            r = D.optimizar_seleccion(ls, ofertas, provs, fr, hoy, pol.get("dias_aprobacion", 1))
            r["requiere_aprobacion"] = True
    nombres = {p.proveedor_id: p.nombre for p in provs}
    r["nombres_proveedores"] = nombres
    r["fecha_requerida"] = fecha_requerida
    r["ids_consultados"] = sorted(nombres)
    return r


def compare_quotations(ctx: Ctx, solicitud_id: str) -> dict:
    db = ctx.db
    lineas = db.q("SELECT material, cantidad, fecha_requerida FROM solicitud_lineas WHERE solicitud_id=? AND estado NOT IN ('anulada','fusionada')",
                  (solicitud_id,))
    if not lineas:
        raise ErrorHerramienta(f"La solicitud {solicitud_id} no tiene líneas vigentes.")
    fr = min(date.fromisoformat(l["fecha_requerida"]) for l in lineas)
    solicitadas = {l["material"]: l["cantidad"] for l in lineas}
    pol = db.politica()
    evaluadas = []
    for c in db.q("SELECT * FROM cotizaciones WHERE solicitud_id=?", (solicitud_id,)):
        cl = db.q("SELECT material, cantidad, precio FROM cotizacion_lineas WHERE cotizacion_id=?", (c["id"],))
        neto_prov = sum(x["cantidad"] * x["precio"] for x in cl)
        dias_ap = pol.get("dias_aprobacion", 1) if neto_prov >= pol.get("umbral_oc_automatica_clp", 1e12) else 0
        ev = D.evaluar_cotizacion(cl, solicitadas, c["plazo_dias"], c["flete"], db.hoy(), fr, date.fromisoformat(c["vigencia"]), dias_ap)
        prov = proveedor(db, c["proveedor_id"])
        ev.update({"cotizacion": c["id"], "proveedor_id": c["proveedor_id"], "proveedor": prov["razon_social"],
                   "cumplimiento_historico": prov["cumplimiento"], "lineas": cl,
                   "precio_unitario_promedio": round(neto_prov / max(1, sum(x["cantidad"] for x in cl)))})
        ev["valida"] = ev["cumple_plazo"] and not ev["vencida"] and not ev["incompleta"] and not ev["diferencias"]
        evaluadas.append(ev)
    validas = [e for e in evaluadas if e["valida"]]
    elegida = min(validas, key=lambda e: (e["neto_mas_flete"], -e["cumplimiento_historico"])) if validas else None
    menor_unitario = min(evaluadas, key=lambda e: e["neto"]) if evaluadas else None
    return {"solicitud_id": solicitud_id, "fecha_requerida": fr.isoformat(), "cotizaciones": evaluadas,
            "recomendada": elegida["cotizacion"] if elegida else None,
            "menor_precio_unitario": menor_unitario["cotizacion"] if menor_unitario else None,
            "diferencia_vs_menor_precio": (elegida["neto_mas_flete"] - menor_unitario["neto_mas_flete"]) if elegida and menor_unitario else None,
            "ids_consultados": [solicitud_id] + [e["cotizacion"] for e in evaluadas]}


def _crear_oc(db: DB, proveedor_id: str, lineas: list[dict], fecha_entrega: str, solicitud_id: str | None, flete: float,
              autorizacion: str) -> str:
    oid = siguiente_id(db, "ordenes_compra", "OC")
    neto = sum(float(l["cantidad"]) * float(l["precio"]) for l in lineas)
    db.ejecutar("INSERT INTO ordenes_compra VALUES (?,?,?,?,?,?,?,?,?,?)",
                (oid, proveedor_id, solicitud_id, db.hoy().isoformat(), fecha_entrega, 1, "emitida", neto, flete, autorizacion))
    for l in lineas:
        db.ejecutar("INSERT INTO oc_lineas VALUES (?,?,?,?,0,?,?)",
                    (oid, l["material"], l["cantidad"], l["precio"], l.get("partida"), l.get("linea_id")))
        if l.get("linea_id"):
            db.ejecutar("UPDATE solicitud_lineas SET estado='en_orden_compra', referencia=? WHERE id=?", (oid, l["linea_id"]))
    if solicitud_id:
        db.ejecutar("UPDATE cotizaciones SET estado='adjudicada' WHERE solicitud_id=? AND proveedor_id=?", (solicitud_id, proveedor_id))
        db.ejecutar("UPDATE cotizaciones SET estado='no_adjudicada' WHERE solicitud_id=? AND proveedor_id<>? AND estado='recibida'",
                    (solicitud_id, proveedor_id))
    return oid


def create_purchase_request(ctx: Ctx, proveedor_id: str, lineas: list[dict], fecha_entrega_estimada: str,
                            solicitud_id: str | None = None, flete: float = 0, motivo: str = "") -> dict:
    """Si cumple la política, emite la OC (nivel 2, autorizada por política). Si no, crea una decisión de un toque (nivel 3)."""
    db = ctx.db
    prov = proveedor(db, proveedor_id)
    pol = db.politica()
    neto = sum(float(l["cantidad"]) * float(l["precio"]) for l in lineas)
    payload = {"proveedor_id": proveedor_id, "lineas": lineas, "fecha_entrega": fecha_entrega_estimada,
               "solicitud_id": solicitud_id, "flete": flete}
    if neto < pol.get("umbral_oc_automatica_clp", 0):
        aut = crear_autorizacion(db, "emitir_oc", "politica", f"OC a {prov['razon_social']} por {D.clp(neto)}",
                                 f"Bajo el umbral de {D.clp(pol['umbral_oc_automatica_clp'])}. {motivo}", payload, ctx.actor,
                                 "politica", estado="aprobada_por_politica", resuelto_por=f"Política firmada por {pol.get('firmada_por')}")
        oid = _crear_oc(db, proveedor_id, lineas, fecha_entrega_estimada, solicitud_id, flete, f"politica#{aut}")
        return {"resultado": "oc_emitida_por_politica", "oc_id": oid, "neto": round(neto), "flete": flete,
                "fecha_entrega": fecha_entrega_estimada, "autorizacion_id": aut, "ids_consultados": [proveedor_id, oid]}
    aut = crear_autorizacion(db, "emitir_oc", "humano", f"Aprobar OC a {prov['razon_social']} por {D.clp(neto)} + flete {D.clp(flete)}",
                             motivo or "Supera el umbral de compra automática de la política.", payload, ctx.actor, "administradora_obra")
    return {"resultado": "requiere_aprobacion", "autorizacion_id": aut, "neto": round(neto), "flete": flete,
            "umbral": pol.get("umbral_oc_automatica_clp"), "ids_consultados": [proveedor_id]}


def evaluate_delivery_risk(ctx: Ctx, fecha_requerida: str, fecha_llegada: str) -> dict:
    h = D.holgura_dias(date.fromisoformat(fecha_requerida), date.fromisoformat(fecha_llegada))
    return {"holgura_dias_habiles": h, "riesgo": D.clasificar_riesgo(h), "ids_consultados": []}


def register_warehouse_exit(ctx: Ctx, material_codigo: str, cantidad: float, partida_destino: str, responsable: str) -> dict:
    """Valida la salida de bodega contra la partida autorizada. Si no corresponde, bloquea y pide autorización."""
    db = ctx.db
    m = material(db, material_codigo)
    p = partida(db, partida_destino)
    reservado_partida = float(db.uno("SELECT COALESCE(SUM(cantidad),0) s FROM reservas WHERE material=? AND partida=? AND estado='activa'",
                                     (material_codigo, partida_destino))["s"])
    libre = max(0.0, stock_fisico(db, material_codigo) - stock_reservado(db, material_codigo))
    en_matriz = bool(db.uno("SELECT 1 FROM matriz WHERE material=? AND partida=?", (material_codigo, partida_destino)))
    if en_matriz and cantidad <= reservado_partida + libre:
        usar_reserva = min(cantidad, reservado_partida)
        _consumir_reservas(db, material_codigo, partida_destino, usar_reserva)
        db.ejecutar("INSERT INTO movimientos (fecha,tipo,material,cantidad,partida,responsable,referencia) VALUES (?,?,?,?,?,?,?)",
                    (db.hoy().isoformat(), "salida", material_codigo, cantidad, partida_destino, responsable, "Salida validada por FAENA"))
        return {"resultado": "salida_registrada", "material": material_codigo, "cantidad": cantidad, "partida": partida_destino,
                "ids_consultados": [material_codigo, partida_destino]}
    motivo = []
    if not en_matriz:
        motivo.append(f"{m['nombre']} no está autorizado para la partida {partida_destino} ({p['nombre']}) según la matriz")
    if cantidad > reservado_partida + libre:
        motivo.append(f"no hay stock libre ni reservado para {partida_destino} (libre: {libre:g}, reservado para la partida: {reservado_partida:g})")
    origen = db.uno("SELECT partida, SUM(cantidad) q FROM reservas WHERE material=? AND estado='activa' AND partida<>? "
                    "GROUP BY partida ORDER BY q DESC LIMIT 1", (material_codigo, partida_destino))
    payload = {"material": material_codigo, "cantidad": cantidad, "partida_destino": partida_destino,
               "partida_origen": origen["partida"] if origen else None, "responsable": responsable}
    aut = crear_autorizacion(db, "reasignar_material", "humano",
                             f"Reasignar {D.cant(cantidad, m['unidad'])} de {m['nombre']} a {partida_destino}",
                             "; ".join(motivo) + (f". Se propone tomarlo de la reserva de {origen['partida']}." if origen else "."),
                             payload, ctx.actor, "jefe_terreno")
    return {"resultado": "bloqueada_requiere_autorizacion", "motivo": motivo, "autorizacion_id": aut,
            "partida_origen_propuesta": payload["partida_origen"], "ids_consultados": [material_codigo, partida_destino]}


def _consumir_reservas(db: DB, material_codigo: str, partida_codigo: str, cantidad: float) -> None:
    restante = cantidad
    for r in db.q("SELECT * FROM reservas WHERE material=? AND partida=? AND estado='activa' ORDER BY id", (material_codigo, partida_codigo)):
        if restante <= 0:
            break
        usar = min(restante, r["cantidad"])
        if usar >= r["cantidad"]:
            db.ejecutar("UPDATE reservas SET estado='consumida' WHERE id=?", (r["id"],))
        else:
            db.ejecutar("UPDATE reservas SET cantidad=? WHERE id=?", (r["cantidad"] - usar, r["id"]))
        restante -= usar


def register_material_receipt(ctx: Ctx, oc_id: str, lineas: list[dict], responsable: str, guia: str = "") -> dict:
    db = ctx.db
    oc = db.uno("SELECT * FROM ordenes_compra WHERE id=?", (oc_id,))
    if not oc:
        raise ErrorHerramienta(f"OC {oc_id} no existe.")
    diferencias = []
    for l in lineas:
        ol = db.uno("SELECT * FROM oc_lineas WHERE oc_id=? AND material=?", (oc_id, l["material"]))
        if not ol:
            diferencias.append({"material": l["material"], "motivo": "no está en la OC"})
            continue
        q = float(l["cantidad"])
        db.ejecutar("UPDATE oc_lineas SET recibida=recibida+? WHERE oc_id=? AND material=?", (q, oc_id, l["material"]))
        db.ejecutar("INSERT INTO movimientos (fecha,tipo,material,cantidad,partida,responsable,referencia) VALUES (?,?,?,?,?,?,?)",
                    (db.hoy().isoformat(), "recepcion", l["material"], q, ol["partida"], responsable, f"{oc_id} guía {guia}"))
        if ol["recibida"] + q != ol["cantidad"]:
            diferencias.append({"material": l["material"], "pedido": ol["cantidad"], "recibido_acumulado": ol["recibida"] + q})
    pend = db.uno("SELECT COUNT(*) n FROM oc_lineas WHERE oc_id=? AND recibida<cantidad", (oc_id,))["n"]
    db.ejecutar("UPDATE ordenes_compra SET estado=? WHERE id=?", ("recibida_parcial" if pend else "recibida_total", oc_id))
    return {"oc_id": oc_id, "estado": "recibida_parcial" if pend else "recibida_total", "diferencias": diferencias,
            "ids_consultados": [oc_id]}


def request_authorization(ctx: Ctx, tipo: str, titulo: str, detalle: str, payload: dict | None = None,
                          aprobador_rol: str = "administradora_obra") -> dict:
    aut = crear_autorizacion(ctx.db, tipo, "humano", titulo, detalle, payload or {}, ctx.actor, aprobador_rol)
    return {"autorizacion_id": aut, "estado": "pendiente", "ids_consultados": []}


def create_alert(ctx: Ctx, severidad: str, tipo: str, detalle: str, accion: str, entidad: str = "") -> dict:
    aid = crear_alerta(ctx.db, severidad, tipo, detalle, accion, entidad, f"{tipo}:{entidad}:{ctx.db.hoy()}", origen="agente")
    return {"alerta_id": aid, "ids_consultados": []}


def get_agent_activity(ctx: Ctx, n: int = 20) -> dict:
    return {"eventos": ctx.db.q("SELECT id, ts_sim, tipo, herramienta, justificacion, actor FROM eventos ORDER BY id DESC LIMIT ?", (n,)),
            "ids_consultados": []}


def monitor_pending_requests(ctx: Ctx) -> dict:
    from .monitor import ejecutar_monitor
    return ejecutar_monitor(ctx.db, registrar_evento=False)


# =============================================================================================
# Plata parada: cámaras de la obra, arriendos ociosos y material quieto
# =============================================================================================
def check_site_cameras(ctx: Ctx) -> dict:
    from . import camaras as CAM
    fotos = CAM.capturar_todas(ctx.db)
    estados = [CAM.estado_camara(ctx.db, c["id"]) for c in ctx.db.q("SELECT id FROM camaras")]
    return {"fotos": fotos, "camaras": estados, "ids_consultados": [c["camara"] for c in estados],
            "nota": "Días sin movimiento medidos comparando la foto diaria de cada punto vigilado (OpenCV, sin IA)."}


def find_idle_money(ctx: Ctx) -> dict:
    from . import plata_parada as PP
    r = PP.calcular(ctx.db)
    r.pop("camaras", None)
    return r


def request_rental_return(ctx: Ctx, arriendo_id: str) -> dict:
    from . import plata_parada as PP
    return PP.solicitar_retiro(ctx.db, arriendo_id, ctx.actor)


def flag_idle_material(ctx: Ctx, material_codigo: str) -> dict:
    from . import plata_parada as PP
    return PP.avisar_material(ctx.db, material_codigo, ctx.actor)


# =============================================================================================
# Registro de herramientas (esquemas para el tool calling)
# =============================================================================================
def _s(props: dict, req: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": req}


STR, NUM, INT = {"type": "string"}, {"type": "number"}, {"type": "integer"}
FECHA = {"type": "string", "description": "AAAA-MM-DD"}
LINEAS = {"type": "array", "items": _s({"material": STR, "cantidad": NUM, "fecha_requerida": FECHA}, ["material", "cantidad"])}
LINEAS_OC = {"type": "array", "items": _s({"material": STR, "cantidad": NUM, "precio": NUM, "partida": STR, "linea_id": INT},
                                           ["material", "cantidad", "precio"])}

HERRAMIENTAS: dict[str, tuple] = {
    "get_project_context": (get_project_context, "Contexto de la obra: fecha simulada, política, partidas y usuarios.", _s({}, [])),
    "search_material_catalog": (search_material_catalog, "Busca materiales del catálogo por texto libre (sinónimos chilenos).",
                                _s({"texto": STR, "max_resultados": INT}, ["texto"])),
    "validate_work_item": (validate_work_item, "Valida una partida y si el material está en su matriz (control de cantidades).",
                           _s({"partida_codigo": STR, "material_codigo": STR, "cantidad": NUM}, ["partida_codigo"])),
    "check_available_stock": (check_available_stock, "Disponible neto: físico − reservado + OC confirmadas a tiempo. Cotizaciones no cuentan.",
                              _s({"material_codigo": STR, "fecha_requerida": FECHA, "partida_codigo": STR}, ["material_codigo", "fecha_requerida"])),
    "check_pending_orders": (check_pending_orders, "OC, solicitudes abiertas y cotizaciones de un material.",
                             _s({"material_codigo": STR}, ["material_codigo"])),
    "detect_duplicate_requests": (detect_duplicate_requests, "Clasifica una necesidad como NUEVA, DUPLICADO o ADICIONAL_LEGITIMO.",
                                  _s({"material_codigo": STR, "partida_codigo": STR, "cantidad": NUM, "fecha_requerida": FECHA},
                                     ["material_codigo", "partida_codigo", "cantidad", "fecha_requerida"])),
    "create_material_request": (create_material_request, "Registra una solicitud confirmada (omite duplicados automáticamente).",
                                _s({"solicitante": STR, "partida_codigo": STR, "lineas": LINEAS, "texto_original": STR, "prioridad": STR},
                                   ["solicitante", "partida_codigo", "lineas"])),
    "reserve_stock": (reserve_stock, "Reserva stock libre de bodega para una línea de solicitud y calcula lo que falta comprar.",
                      _s({"linea_id": INT}, ["linea_id"])),
    "optimize_supplier_selection": (optimize_supplier_selection, "Combinación de proveedores de menor costo total puesto en obra que cumple plazo.",
                                    _s({"lineas": LINEAS, "fecha_requerida": FECHA, "excluir_proveedores": {"type": "array", "items": STR}},
                                       ["lineas", "fecha_requerida"])),
    "compare_quotations": (compare_quotations, "Compara las cotizaciones recibidas de una solicitud (plazo, totales, IVA, diferencias).",
                           _s({"solicitud_id": STR}, ["solicitud_id"])),
    "create_purchase_request": (create_purchase_request, "Emite OC si cumple la política; si no, crea una decisión de un toque.",
                                _s({"proveedor_id": STR, "lineas": LINEAS_OC, "fecha_entrega_estimada": FECHA, "solicitud_id": STR,
                                    "flete": NUM, "motivo": STR}, ["proveedor_id", "lineas", "fecha_entrega_estimada"])),
    "evaluate_delivery_risk": (evaluate_delivery_risk, "Holgura en días hábiles y nivel de riesgo.",
                               _s({"fecha_requerida": FECHA, "fecha_llegada": FECHA}, ["fecha_requerida", "fecha_llegada"])),
    "register_warehouse_exit": (register_warehouse_exit, "Registra una salida de bodega validando la partida; si no corresponde, la bloquea.",
                                _s({"material_codigo": STR, "cantidad": NUM, "partida_destino": STR, "responsable": STR},
                                   ["material_codigo", "cantidad", "partida_destino", "responsable"])),
    "register_material_receipt": (register_material_receipt, "Registra la recepción (total o parcial) de una OC.",
                                  _s({"oc_id": STR, "lineas": {"type": "array", "items": _s({"material": STR, "cantidad": NUM}, ["material", "cantidad"])},
                                      "responsable": STR, "guia": STR}, ["oc_id", "lineas", "responsable"])),
    "request_authorization": (request_authorization, "Crea una decisión de un toque para un humano.",
                              _s({"tipo": STR, "titulo": STR, "detalle": STR, "payload": {"type": "object"}, "aprobador_rol": STR},
                                 ["tipo", "titulo", "detalle"])),
    "create_alert": (create_alert, "Crea una alerta interna.",
                     _s({"severidad": STR, "tipo": STR, "detalle": STR, "accion": STR, "entidad": STR}, ["severidad", "tipo", "detalle", "accion"])),
    "check_site_cameras": (check_site_cameras, "Toma la foto de hoy de las cámaras fijas (bodega/acopio) y entrega cuántos días lleva "
                           "sin moverse cada punto vigilado (equipo arrendado o material).", _s({}, [])),
    "find_idle_money": (find_idle_money, "Plata parada hoy: arriendos pagados sin uso (gasto evitable, por día) y material quieto "
                        "(capital inmovilizado), con evidencia y la acción que permite la política.", _s({}, [])),
    "request_rental_return": (request_rental_return, "Pide el retiro de un equipo arrendado ocioso. Si la política lo permite "
                              "(partida terminada + evidencia) se ejecuta; si no, queda como decisión de un toque.",
                              _s({"arriendo_id": STR}, ["arriendo_id"])),
    "flag_idle_material": (flag_idle_material, "Deja el aviso de un material parado con su acción (usar antes de comprar, "
                           "frenar una compra en curso, o devolver/trasladar).", _s({"material_codigo": STR}, ["material_codigo"])),
    "monitor_pending_requests": (monitor_pending_requests, "Revisa solicitudes, OC y cotizaciones abiertas y genera alertas.", _s({}, [])),
    "get_agent_activity": (get_agent_activity, "Últimas acciones del agente.", _s({"n": INT}, [])),
}


def esquemas_para_llm() -> list[dict]:
    return [{"name": n, "description": d, "input_schema": s} for n, (_, d, s) in HERRAMIENTAS.items()]


def ejecutar(ctx: Ctx, nombre: str, args: dict, justificacion: str = "") -> dict:
    if nombre not in HERRAMIENTAS:
        res = {"error": f"Herramienta desconocida: {nombre}"}
    else:
        try:
            res = HERRAMIENTAS[nombre][0](ctx, **args)
        except ErrorHerramienta as e:
            res = {"error": str(e)}
        except TypeError as e:
            res = {"error": f"Argumentos inválidos para {nombre}: {e}"}
    registrar(ctx.db, "herramienta", nombre, args, res, res.get("ids_consultados", []) if isinstance(res, dict) else [],
              justificacion, ctx.actor, ctx.sesion)
    return res


# =============================================================================================
# Ejecución de decisiones humanas (un toque)
# =============================================================================================
def resolver_decision(db: DB, aut_id: int, accion: str, usuario: str) -> dict:
    a = db.uno("SELECT * FROM autorizaciones WHERE id=?", (aut_id,))
    if not a:
        raise ErrorHerramienta("Decisión no encontrada.")
    if a["estado"] != "pendiente":
        raise ErrorHerramienta(f"La decisión ya está {a['estado']}.")
    p = json.loads(a["payload"])
    resultado: dict = {"decision": aut_id, "accion": accion}
    if accion == "rechazar":
        db.ejecutar("UPDATE autorizaciones SET estado='rechazada', resuelto_por=?, resuelto_en=? WHERE id=?",
                    (usuario, db.hoy().isoformat(), aut_id))
        registrar(db, "decision_humana", None, {"id": aut_id}, {"estado": "rechazada"}, [str(aut_id)], f"Rechazada por {usuario}", usuario)
        return {**resultado, "estado": "rechazada"}

    if a["tipo"] == "emitir_oc":
        oid = _crear_oc(db, p["proveedor_id"], p["lineas"], p["fecha_entrega"], p.get("solicitud_id"), p.get("flete", 0),
                        f"humano#{aut_id}:{usuario}")
        resultado["oc_id"] = oid
    elif a["tipo"] == "cambiar_proveedor":
        db.ejecutar("UPDATE ordenes_compra SET estado='anulada' WHERE id=?", (p["oc_anterior"],))
        oid = _crear_oc(db, p["proveedor_id"], p["lineas"], p["fecha_entrega"], p.get("solicitud_id"), p.get("flete", 0),
                        f"humano#{aut_id}:{usuario}")
        db.ejecutar("UPDATE alertas SET estado='resuelta' WHERE entidad=? AND estado='abierta'", (p["oc_anterior"],))
        resultado.update({"oc_anulada": p["oc_anterior"], "oc_nueva": oid})
    elif a["tipo"] == "reasignar_material":
        if p.get("partida_origen"):
            _consumir_reservas(db, p["material"], p["partida_origen"], p["cantidad"])
        db.ejecutar("INSERT INTO movimientos (fecha,tipo,material,cantidad,partida,responsable,referencia) VALUES (?,?,?,?,?,?,?)",
                    (db.hoy().isoformat(), "salida", p["material"], p["cantidad"], p["partida_destino"], p["responsable"],
                     f"Reasignación autorizada #{aut_id} por {usuario} (desde {p.get('partida_origen')})"))
        if p.get("partida_origen"):
            crear_alerta(db, "Media", "reponer_reserva", f"Se tomaron {p['cantidad']:g} de {p['material']} de la reserva de {p['partida_origen']}. "
                         "Revisar si hay que reponer.", "El agente evaluará la reposición en la próxima solicitud.", p["partida_origen"],
                         f"reponer:{aut_id}", origen="decision")
        resultado["salida"] = "registrada"
    elif a["tipo"] == "retiro_arriendo":
        db.ejecutar("UPDATE arriendos SET estado='retiro_solicitado' WHERE id=?", (p["arriendo_id"],))
        resultado["arriendo"] = p["arriendo_id"]
    db.ejecutar("UPDATE autorizaciones SET estado='aprobada', resuelto_por=?, resuelto_en=? WHERE id=?",
                (usuario, db.hoy().isoformat(), aut_id))
    registrar(db, "decision_humana", None, {"id": aut_id, "tipo": a["tipo"]}, resultado, [str(aut_id)], f"Aprobada por {usuario}", usuario)
    return {**resultado, "estado": "aprobada"}
