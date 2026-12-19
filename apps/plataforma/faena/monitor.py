"""
Monitor proactivo: revisa la obra sin que nadie pregunte, sobre la fecha del reloj simulado.
Las alertas se generan con reglas determinísticas. Para los riesgos críticos el agente
busca la alternativa y la deja propuesta como decisión de un toque.
"""
from __future__ import annotations

import json
import threading
import time
from datetime import date, timedelta

from . import dominio as D
from .db import DB
from .eventos import registrar
from .herramientas import Ctx, crear_alerta, crear_autorizacion, optimize_supplier_selection


def ejecutar_monitor(db: DB, registrar_evento: bool = True) -> dict:
    hoy = db.hoy()
    pol = db.politica()
    nuevas: list[int] = []
    ctx = Ctx(db, actor="monitor")

    def alerta(*a, **k):
        aid = crear_alerta(db, *a, **k)
        if aid:
            nuevas.append(aid)
        return aid

    # 0) Cámaras: una foto al día. Con reloj real, todas (también la simulada); en la demo, la simulada
    #    toma su foto al avanzar el reloj.
    from . import camaras
    reloj_real = db.get_config("reloj") == "real"
    for c in db.q("SELECT id FROM camaras" + ("" if reloj_real else " WHERE es_simulada=0")):
        camaras.tomar_foto(db, c["id"])

    # 1) OC cuya fecha de entrega ya no cumple la fecha requerida → riesgo y alternativa
    for oc in db.q("SELECT * FROM ordenes_compra WHERE estado IN ('emitida','recibida_parcial')"):
        lineas = db.q("SELECT l.material, l.cantidad - l.recibida AS pendiente, l.precio, sl.fecha_requerida, sl.id AS linea_id, sl.partida "
                      "FROM oc_lineas l LEFT JOIN solicitud_lineas sl ON sl.solicitud_id=? AND sl.material=l.material "
                      "WHERE l.oc_id=? AND l.cantidad>l.recibida", (oc["solicitud_id"], oc["id"]))
        fechas_req = [date.fromisoformat(l["fecha_requerida"]) for l in lineas if l["fecha_requerida"]]
        if not fechas_req or not oc["fecha_entrega"]:
            continue
        freq = min(fechas_req)
        llegada = date.fromisoformat(oc["fecha_entrega"])
        h = D.holgura_dias(freq, llegada)
        riesgo = D.clasificar_riesgo(h)
        prov = db.uno("SELECT razon_social FROM proveedores WHERE id=?", (oc["proveedor_id"],))["razon_social"]
        if h < 0:
            alt = optimize_supplier_selection(ctx, [{"material": l["material"], "cantidad": l["pendiente"]} for l in lineas],
                                              freq.isoformat(), excluir_proveedores=[oc["proveedor_id"]])
            texto_alt = "No hay proveedor alternativo que llegue a tiempo; evaluar reprogramar la partida."
            if alt.get("factible") and len(alt.get("detalle_por_proveedor", {})) == 1:
                pid, det = next(iter(alt["detalle_por_proveedor"].items()))
                if pid:
                    precios = {l["material"]: l["precio"] for l in det["lineas"]}
                    costo_actual = sum(l["pendiente"] * l["precio"] for l in lineas)
                    sobrecosto = det["total"] - costo_actual
                    nombre = alt["nombres_proveedores"][pid]
                    texto_alt = (f"Alternativa: {nombre} entrega el {D.fecha_cl(det['llegada'])} por {D.clp(det['total'])} "
                                 f"({'+' if sobrecosto >= 0 else ''}{D.clp(sobrecosto)} vs. la OC actual).")
                    clave_dec = f"cambio:{oc['id']}:{oc['fecha_entrega']}"
                    if not db.uno("SELECT id FROM autorizaciones WHERE tipo='cambiar_proveedor' AND payload LIKE ? AND estado='pendiente'",
                                  (f'%"clave": "{clave_dec}"%',)):
                        crear_autorizacion(
                            db, "cambiar_proveedor", "humano",
                            f"Cambiar {oc['id']} de {prov} a {nombre} (+{D.clp(max(0, sobrecosto))})",
                            f"{prov} postergó la entrega al {D.fecha_cl(llegada)}; la partida lo necesita el {D.fecha_cl(freq)}. "
                            f"{nombre} llega el {D.fecha_cl(det['llegada'])}. Anular la OC actual requiere aprobación.",
                            {"clave": clave_dec, "oc_anterior": oc["id"], "proveedor_id": pid, "solicitud_id": oc["solicitud_id"],
                             "fecha_entrega": det["llegada"], "flete": det["flete"],
                             "lineas": [{"material": l["material"], "cantidad": l["pendiente"], "precio": precios[l["material"]],
                                         "partida": l["partida"], "linea_id": l["linea_id"]} for l in lineas]},
                            "monitor", "administradora_obra")
            alerta("Crítica", "entrega_atrasada_vs_requerida",
                   f"{oc['id']} ({prov}) llega el {D.fecha_cl(llegada)} y la partida necesita el material el {D.fecha_cl(freq)} "
                   f"(holgura {h} día{'' if abs(h) == 1 else 's'} hábil{'' if abs(h) == 1 else 'es'}). {texto_alt}", "Aprobar el cambio de proveedor propuesto o reprogramar la partida.",
                   oc["id"], f"atraso:{oc['id']}:{oc['fecha_entrega']}")
        elif riesgo == "Alto" and not oc["confirmada"]:
            alerta("Alta", "oc_sin_despacho_confirmado", f"{oc['id']} ({prov}) no tiene despacho confirmado y la holgura es de {h} días.",
                   "Pedir confirmación al proveedor (recordatorio automático por política).", oc["id"], f"noconf:{oc['id']}:{hoy}")
        if llegada < hoy and oc["estado"] == "emitida":
            alerta("Alta", "entrega_atrasada", f"{oc['id']} ({prov}) debía llegar el {D.fecha_cl(llegada)} y no hay recepción registrada.",
                   "Llamar al proveedor; si no despacha hoy, activar alternativa.", oc["id"], f"vencida:{oc['id']}")

    # 2) Líneas por comprar sin OC ni cotización, con poca holgura
    for l in db.q("SELECT l.*, m.nombre, m.unidad FROM solicitud_lineas l JOIN materiales m ON m.codigo=l.material "
                  "WHERE l.estado IN ('por_comprar','reservada_parcial','confirmada')"):
        cots = db.uno("SELECT COUNT(*) n FROM cotizaciones WHERE solicitud_id=? AND estado='recibida'", (l["solicitud_id"],))["n"]
        if cots:
            continue
        llegada = D.fecha_llegada_estimada(hoy, pol.get("dias_aprobacion", 1), 2)
        h = D.holgura_dias(date.fromisoformat(l["fecha_requerida"]), llegada)
        if h <= 2:
            alerta("Alta" if h >= 0 else "Crítica", "material_sin_cotizacion",
                   f"{l['solicitud_id']}: {D.cant(l['cantidad_comprar'] or l['cantidad'], l['unidad'])} de {l['nombre']} para {l['partida']} sin cotización ni OC "
                   f"(se necesita el {D.fecha_cl(l['fecha_requerida'])}).", "El agente puede cotizar y comprar dentro de la política.",
                   l["solicitud_id"], f"sincot:{l['id']}")

    # 3) Cotizaciones vencidas
    for c in db.q("SELECT c.*, p.razon_social FROM cotizaciones c JOIN proveedores p ON p.id=c.proveedor_id "
                  "WHERE c.estado='recibida' AND c.vigencia < ?", (hoy.isoformat(),)):
        alerta("Media", "cotizacion_vencida", f"{c['id']} de {c['razon_social']} venció el {D.fecha_cl(c['vigencia'])}.",
               "Pedir actualización de precio antes de adjudicar.", c["id"], f"vencida:{c['id']}")

    # 4) Posibles duplicados entre solicitudes ya abiertas
    grupos = db.q("SELECT l.material, l.partida, COUNT(*) n, GROUP_CONCAT(l.solicitud_id) sols, SUM(l.cantidad) total, "
                  "m.nombre, m.unidad FROM solicitud_lineas l JOIN materiales m ON m.codigo=l.material "
                  "WHERE l.estado IN ('por_comprar','confirmada','en_cotizacion') GROUP BY l.material, l.partida HAVING n>1")
    for g in grupos:
        alerta("Media", "posible_duplicado", f"Las solicitudes {g['sols'].replace(',', ' y ')} piden {g['nombre']} para {g['partida']} (total {D.cant(g['total'], g['unidad'])}).",
               "Confirmar con los solicitantes si es una sola necesidad; el agente propone fusionarlas.", g["sols"],
               f"dup:{g['material']}:{g['partida']}:{g['sols']}")

    # 5) Arriendos activos de partidas terminadas (según documentos; el recorrido lo confirma con evidencia)
    for a in db.q("SELECT a.*, p.fecha_termino, p.nombre pn FROM arriendos a JOIN partidas p ON p.codigo=a.partida "
                  "WHERE a.estado='activo' AND p.estado='terminada'"):
        dias = (hoy - date.fromisoformat(a["fecha_termino"])).days
        if dias > pol.get("dias_gracia_arriendo", 2):
            costo = dias * a["tarifa_diaria"] * a["cantidad"]
            alerta("Media", "arriendo_partida_terminada",
                   f"{a['id']}: {a['cantidad']:g} × {a['tipo']} siguen arrendados y la partida {a['partida']} ({a['pn']}) terminó hace {dias} días "
                   f"(~{D.clp(costo)}).", "Confirmar en el próximo recorrido y pedir el retiro.", a["id"], f"arrdoc:{a['id']}", costo=costo)

    # 6) Revisión diaria de plata parada (operación): una vez por día, ejecuta lo que permite la política
    if reloj_real and db.get_config("revision_diaria") != hoy.isoformat():
        from . import plata_parada
        db.set_config("revision_diaria", hoy.isoformat())
        plata_parada.revisar(db, "monitor")

    # 7) Respaldo de fotos en S3 (si está configurado). Un fallo de red nunca detiene el monitor.
    from . import nube
    try:
        nube.subir_pendientes(db)
    except Exception as e:
        registrar(db, "error", "respaldar_fotos_nube", None, {"error": str(e)[:200]}, [], "Falló el respaldo en S3; se reintenta", "monitor")

    if registrar_evento:
        registrar(db, "monitor", None, {"hoy": hoy.isoformat()}, {"alertas_nuevas": len(nuevas)},
                  [str(i) for i in nuevas], "Revisión automática programada", "monitor")
    return {"hoy": hoy.isoformat(), "alertas_nuevas": len(nuevas), "ids": nuevas, "ids_consultados": []}


def avanzar_reloj(db: DB, dias: int) -> dict:
    from . import camaras, plata_parada
    inicio = db.hoy()
    nuevo = inicio + timedelta(days=dias)
    for k in range(1, dias + 1):              # la cámara saca su foto cada día que pasa
        for c in db.q("SELECT id FROM camaras"):
            camaras.tomar_foto(db, c["id"], inicio + timedelta(days=k), registrar_evento=False)
    db.set_config("hoy_simulado", nuevo.isoformat())
    registrar(db, "reloj", None, {"dias": dias}, {"hoy": nuevo.isoformat()}, [], f"Reloj simulado avanzado {dias} día(s)", "demo")
    res = ejecutar_monitor(db)
    res["plata_parada"] = plata_parada.revisar(db, "monitor")
    return {"hoy": nuevo.isoformat(), **res}


def proveedor_posterga(db: DB, oc_id: str, dias_habiles: int = 4) -> dict:
    """Escenario D: simula que llega un correo del proveedor reprogramando la entrega."""
    oc = db.uno("SELECT * FROM ordenes_compra WHERE id=?", (oc_id,))
    if not oc:
        return {"error": f"{oc_id} no existe"}
    nueva = D.sumar_dias_habiles(date.fromisoformat(oc["fecha_entrega"]), dias_habiles)
    db.ejecutar("UPDATE ordenes_compra SET fecha_entrega=? WHERE id=?", (nueva.isoformat(), oc_id))
    prov = db.uno("SELECT razon_social FROM proveedores WHERE id=?", (oc["proveedor_id"],))["razon_social"]
    registrar(db, "percepcion", "correo_proveedor", {"oc": oc_id},
              {"mensaje": f"{prov}: por quiebre de stock, la entrega de {oc_id} se reprograma al {D.fecha_cl(nueva)}."},
              [oc_id], "Correo entrante del proveedor (simulado para la demo)", "proveedor")
    return {"oc_id": oc_id, "fecha_anterior": oc["fecha_entrega"], "fecha_nueva": nueva.isoformat()}


class MonitorEnSegundoPlano:
    def __init__(self, db: DB, segundos: int):
        self.db, self.segundos = db, segundos
        self._stop = threading.Event()

    def iniciar(self):
        if self.segundos <= 0:
            return
        threading.Thread(target=self._ciclo, daemon=True).start()

    def _ciclo(self):
        while not self._stop.wait(self.segundos):
            try:
                ejecutar_monitor(self.db)
            except Exception as e:  # el monitor nunca debe botar el servidor
                registrar(self.db, "error", None, None, {"error": str(e)}, [], "Error en monitor", "monitor")

    def detener(self):
        self._stop.set()
