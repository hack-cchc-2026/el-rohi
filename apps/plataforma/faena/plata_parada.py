"""
¿Cuánta plata tenemos parada en la obra hoy, y qué hacemos con ella?

Dos fuentes, separadas porque no son lo mismo:
- Gasto evitable: equipos ARRENDADOS que no se usan (se pagan por día). Fuente: arriendos + partidas + evidencia
  de la cámara o del recorrido. Sigue costando cada día que pasa.
- Capital inmovilizado: MATERIAL comprado que no se mueve. No se pierde, pero está parado, se deteriora o se vuelve
  a comprar porque nadie sabía que estaba. Fuente: stock + precio del presupuesto + evidencia de la cámara.

Todo monto sale de la base de datos y de funciones puras de dominio.py. El agente decide qué hacer con cada ítem
(retiro por política, decisión de un toque o aviso); las reglas de la política están aquí, no en el LLM.
"""
from __future__ import annotations

from datetime import date

from . import camaras as CAM
from . import dominio as D
from .db import DB
from .eventos import registrar
from .herramientas import crear_alerta, crear_autorizacion, oc_pendientes, stock_fisico, stock_reservado

ESTADOS_ACTIVOS = ("en_ejecucion", "por_iniciar")


def _evidencia_camara(db: DB) -> dict[str, dict]:
    """referencia (ARR-xxx / MAT-xxx) → punto vigilado con sus días sin movimiento."""
    ev = {}
    for cam in db.q("SELECT id FROM camaras"):
        est = CAM.estado_camara(db, cam["id"])
        for p in est["puntos"]:
            ev[p["referencia"]] = {**p, "camara": cam["id"], "foto": est["foto"], "fecha_foto": est["fecha_foto"]}
    return ev


def _evidencia_recorrido(db: DB, arriendo: dict) -> bool:
    return bool(db.uno("SELECT 1 FROM alertas WHERE origen='recorrido' AND tipo='equipo_arrendado_ocioso' AND entidad=?",
                       (arriendo["zona"],)))


def calcular(db: DB) -> dict:
    hoy, pol = db.hoy(), db.politica()
    gracia = pol.get("dias_gracia_arriendo", 2)
    quieto_equipo = pol.get("dias_equipo_sin_uso", 3)
    quieto_material = pol.get("dias_material_sin_movimiento", 7)
    ev = _evidencia_camara(db)
    arriendos, materiales = [], []

    for a in db.q("SELECT a.*, p.estado pe, p.fecha_termino, p.nombre pn FROM arriendos a "
                  "LEFT JOIN partidas p ON p.codigo=a.partida WHERE a.estado='activo' ORDER BY a.id"):
        cam = ev.get(a["id"])
        quieto = cam["dias_sin_movimiento"] if cam else None
        recorrido = _evidencia_recorrido(db, a)
        por_dia = D.costo_ocioso(1, a["tarifa_diaria"], a["cantidad"])
        base = {"tipo": "arriendo", "id": a["id"], "nombre": a["tipo"], "cantidad": a["cantidad"], "zona": a["zona"],
                "proveedor": a["proveedor"], "partida": a["partida"], "partida_nombre": a["pn"], "por_dia": por_dia,
                "camara": cam, "evidencia_recorrido": recorrido}
        if a["pe"] == "terminada" and a["fecha_termino"]:
            dias = (hoy - date.fromisoformat(a["fecha_termino"])).days
            if dias <= gracia:
                continue
            con_evidencia = (quieto is not None and quieto >= gracia) or recorrido
            arriendos.append({**base, "dias": dias, "monto": D.costo_ocioso(dias, a["tarifa_diaria"], a["cantidad"]),
                              "motivo": f"la partida {a['partida']} ({a['pn']}) terminó el {D.fecha_cl(date.fromisoformat(a['fecha_termino']))}",
                              "evidencia": ("cámara: sin movimiento hace " + ("al menos " if cam["al_menos"] else "") + f"{quieto} días")
                              if cam and quieto >= gracia else ("confirmado en el recorrido" if recorrido else "todavía no lo veo en cámara ni en recorrido"),
                              "dentro_politica": con_evidencia,
                              "accion": "retiro_por_politica" if con_evidencia else "confirmar_y_retirar"})
        elif quieto is not None and quieto >= quieto_equipo:
            arriendos.append({**base, "dias": quieto, "monto": D.costo_ocioso(quieto, a["tarifa_diaria"], a["cantidad"]),
                              "motivo": f"la partida {a['partida']} ({a['pn']}) sigue en ejecución, pero el equipo no se mueve",
                              "evidencia": f"cámara: sin movimiento hace {quieto} días", "dentro_politica": False,
                              "accion": "decision_devolver"})

    for ref, cam in ev.items():
        if cam["tipo"] != "material" or cam["dias_sin_movimiento"] < quieto_material:
            continue
        m = db.uno("SELECT codigo, nombre, unidad, precio_ref FROM materiales WHERE codigo=?", (ref,))
        if not m:
            continue
        libre = max(0.0, stock_fisico(db, ref) - stock_reservado(db, ref))
        if libre <= 0:
            continue
        usos = db.q("SELECT p.codigo, p.nombre FROM matriz x JOIN partidas p ON p.codigo=x.partida "
                    f"WHERE x.material=? AND p.estado IN ({','.join('?' * len(ESTADOS_ACTIVOS))})", (ref, *ESTADOS_ACTIVOS))
        compras = [o["id"] for o in oc_pendientes(db, ref)] + [r["solicitud_id"] for r in db.q(
            "SELECT DISTINCT solicitud_id FROM solicitud_lineas WHERE material=? AND estado IN ('por_comprar','en_cotizacion')", (ref,))]
        materiales.append({"tipo": "material", "id": ref, "nombre": m["nombre"], "cantidad": libre, "unidad": m["unidad"],
                           "precio": m["precio_ref"], "monto": libre * m["precio_ref"], "dias": cam["dias_sin_movimiento"],
                           "al_menos": cam["al_menos"], "camara": cam, "usos": usos, "compras_en_curso": compras,
                           "evidencia": f"cámara: sin movimiento hace {'al menos ' if cam['al_menos'] else ''}{cam['dias_sin_movimiento']} días",
                           "accion": "frenar_compra" if compras else ("usar_antes_de_comprar" if usos else "decision_devolver_o_trasladar")})

    arriendos.sort(key=lambda i: (not i["dentro_politica"], -i["monto"]))
    materiales.sort(key=lambda i: -i["monto"])
    return {"hoy": hoy.isoformat(), "arriendos": arriendos, "materiales": materiales,
            "gasto_arriendos": sum(i["monto"] for i in arriendos), "gasto_por_dia": sum(i["por_dia"] for i in arriendos),
            "capital_materiales": sum(i["monto"] for i in materiales),
            "en_retiro": [r["id"] for r in db.q("SELECT id FROM arriendos WHERE estado='retiro_solicitado'")],
            "camaras": [CAM.estado_camara(db, c["id"]) for c in db.q("SELECT id FROM camaras")],
            "nota": "Gasto evitable = arriendo pagado sin uso (acumulado a hoy). Capital inmovilizado = valor del material quieto "
                    "a precio del presupuesto (no es pérdida, es plata parada).",
            "ids_consultados": [i["id"] for i in arriendos + materiales]}


# ------------------------------------------------------------------------------------------ acciones
def solicitar_retiro(db: DB, arriendo_id: str, actor: str = "agente") -> dict:
    """Retiro de un equipo arrendado ocioso: por política si hay evidencia y la partida terminó; si no, decisión de un toque."""
    item = next((i for i in calcular(db)["arriendos"] if i["id"] == arriendo_id), None)
    if not item:
        return {"error": f"{arriendo_id} no aparece como arriendo ocioso hoy (o ya se pidió su retiro)."}
    pendiente = db.uno("SELECT id FROM autorizaciones WHERE tipo='retiro_arriendo' AND estado='pendiente' AND payload LIKE ?",
                       (f'%"{arriendo_id}"%',))
    if pendiente:
        return {"resultado": "decision_ya_pendiente", "autorizacion_id": pendiente["id"], "arriendo": arriendo_id}
    titulo = f"Retiro de {item['cantidad']:g} × {item['nombre']} ({arriendo_id})"
    detalle = (f"{item['motivo'].capitalize()}. Evidencia: {item['evidencia']}. Lleva ~{D.clp(item['monto'])} pagados sin uso "
               f"y cuesta {D.clp(item['por_dia'])} por día.")
    payload = {"arriendo_id": arriendo_id, "monto_ocioso": item["monto"], "por_dia": item["por_dia"]}
    if item["dentro_politica"]:
        pol = db.politica()
        aid = crear_autorizacion(db, "retiro_arriendo", "politica", titulo, detalle + f" Retiro pedido a {item['proveedor']} según política.",
                                 payload, actor, "politica", estado="aprobada_por_politica",
                                 resuelto_por=f"Política firmada por {pol.get('firmada_por')}")
        db.ejecutar("UPDATE arriendos SET estado='retiro_solicitado' WHERE id=?", (arriendo_id,))
        db.ejecutar("UPDATE alertas SET estado='resuelta' WHERE clave=?", (f"arrdoc:{arriendo_id}",))
        registrar(db, "accion", "solicitar_retiro_arriendo", {"arriendo": arriendo_id},
                  {"correo": f"Estimados {item['proveedor']}: solicitamos el retiro de {item['cantidad']:g} {item['nombre']} de la obra (simulado)."},
                  [arriendo_id, str(aid)], "Partida terminada y equipo sin uso con evidencia: dentro de la política", actor)
        return {"resultado": "retiro_solicitado_por_politica", "arriendo": arriendo_id, "autorizacion_id": aid,
                "ahorro_por_dia": item["por_dia"], "proveedor": item["proveedor"]}
    rol = "jefe_terreno" if item["accion"] == "confirmar_y_retirar" else "administradora_obra"
    aid = crear_autorizacion(db, "retiro_arriendo", "humano", titulo, detalle + (
        " Confírmame que no se usa y pido el retiro." if item["accion"] == "confirmar_y_retirar"
        else " La partida sigue abierta: ¿lo devuelvo y, si se necesita, lo vuelvo a pedir?"), payload, actor, rol)
    return {"resultado": "decision_de_un_toque", "arriendo": arriendo_id, "autorizacion_id": aid, "aprobador": rol,
            "motivo": "sin evidencia visual" if item["accion"] == "confirmar_y_retirar" else "la partida sigue en ejecución"}


def avisar_material(db: DB, material: str, actor: str = "agente") -> dict:
    item = next((i for i in calcular(db)["materiales"] if i["id"] == material), None)
    if not item:
        return {"error": f"{material} no aparece como material parado hoy."}
    q = D.cant(item["cantidad"], item["unidad"])
    usos = ", ".join(f"{u['codigo']} {u['nombre']}" for u in item["usos"][:3])
    if item["accion"] == "frenar_compra":
        sev, accion = "Alta", (f"Hay compras en curso de este material ({', '.join(item['compras_en_curso'])}) mientras {q} siguen "
                               "parados en bodega: usar primero lo de bodega y ajustar la compra.")
    elif item["accion"] == "usar_antes_de_comprar":
        sev, accion = "Media", f"Lo necesita {usos}: queda disponible en bodega y FAENA lo descuenta antes de comprar."
    else:
        sev, accion = "Media", "Ninguna partida activa lo usa: devolverlo al proveedor o trasladarlo a otra obra."
    aid = crear_alerta(db, sev, "material_parado",
                       f"{q} de {item['nombre']} ({D.clp(item['monto'])}) sin moverse hace {'al menos ' if item['al_menos'] else ''}{item['dias']} días.",
                       accion, material, f"parado:{material}:{db.hoy():%Y-%m}", origen="camara", costo=0,
                       evidencia=[item["camara"]["foto"]] if item["camara"].get("foto") else [])
    return {"resultado": "aviso_creado" if aid else "aviso_ya_existia", "material": material, "accion": item["accion"],
            "valor": item["monto"], "alerta_id": aid}


def revisar(db: DB, actor: str = "monitor") -> list[dict]:
    """Revisión proactiva (al pasar el día): ejecuta lo que permite la política y deja lo demás como decisión o aviso."""
    from .herramientas import Ctx, ejecutar
    ctx = Ctx(db, actor=actor)
    r = calcular(db)
    hechos = []
    for i in r["arriendos"]:
        if not db.uno("SELECT 1 FROM autorizaciones WHERE tipo='retiro_arriendo' AND payload LIKE ?", (f'%"{i["id"]}"%',)):
            hechos.append(ejecutar(ctx, "request_rental_return", {"arriendo_id": i["id"]}, "Revisión diaria de plata parada"))
    for i in r["materiales"]:
        if not db.uno("SELECT 1 FROM alertas WHERE clave=?", (f"parado:{i['id']}:{db.hoy():%Y-%m}",)):
            hechos.append(ejecutar(ctx, "flag_idle_material", {"material_codigo": i["id"]}, "Revisión diaria de plata parada"))
    return hechos
