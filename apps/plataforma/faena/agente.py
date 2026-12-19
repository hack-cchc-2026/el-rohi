"""
Orquestador del agente FAENA AI.

- AgenteIA: un modelo de lenguaje planifica qué herramientas usar y en qué orden (tool calling real).
- AgenteDemo: respaldo SIN IA para presentar sin internet. Usa las mismas herramientas reales,
  pero el plan está escrito en reglas. Se rotula siempre como "Modo demo – sin IA".
"""
from __future__ import annotations

import json
from datetime import date

import requests

from . import config, uso_ia
from . import dominio as D
from .db import DB
from .eventos import registrar
from .herramientas import Ctx, ejecutar, esquemas_para_llm
from .parser_demo import (detectar_intencion, detectar_solicitud_id, extraer_lineas, interpretar_fecha,
                          interpretar_partida)

PROMPT_SISTEMA = """Eres FAENA AI, el agente de abastecimiento de materiales de la obra {obra} ({comuna}, {region}).
Hoy es {hoy} (America/Santiago). Hablas con {usuario} ({rol}).

Tu objetivo: que ninguna partida se detenga por falta de material, al menor costo total puesto en obra,
con trazabilidad completa y SIN darle trabajo extra a las personas.

Reglas:
1. Nunca inventes proveedores, precios, stock, fechas, cantidades ni acciones. Todo dato sale de una herramienta.
2. Toda cantidad, costo, holgura o riesgo la calcula una herramienta. No hagas aritmética que afecte una decisión.
3. Antes de comprar: valida la partida, revisa stock (check_available_stock), revisa duplicados (detect_duplicate_requests)
   y OC pendientes. Una cotización no es stock.
4. Infiere antes de preguntar: la partida habitual de {usuario} es {partida_habitual}; interpreta "pa'l viernes", "mañana", etc.
   según la fecha de hoy. Solo si falta algo crítico que no puedes inferir, haz UNA pregunta breve.
5. Flujo típico de una solicitud: search_material_catalog → validate_work_item → detect_duplicate_requests →
   create_material_request → reserve_stock (por línea) → optimize_supplier_selection (solo lo que falta) →
   create_purchase_request (la política decide si se emite o se pide aprobación) → evaluate_delivery_risk.
6. Lo que cumple la política lo ejecutas y lo informas. Lo que no, queda como decisión de un toque para el responsable.
8. Si preguntan por plata parada, equipos sin uso o material detenido: check_site_cameras → find_idle_money →
   request_rental_return por cada arriendo ocioso y flag_idle_material por cada material quieto. Separa gasto evitable
   (arriendos, sigue corriendo por día) de capital inmovilizado (material). Di qué ejecutaste por política y qué quedó
   como decisión de un toque, con la evidencia (cámara, recorrido o solo documentos).
9. Responde en español chileno simple, como un buen jefe de bodega: frases cortas, montos en CLP ($1.234.567),
   fechas DD/MM/AAAA. Di qué hiciste, qué falta, cuánto cuesta, cuándo llega y qué descartaste y por qué."""


def _contexto_usuario(db: DB, usuario: str) -> dict:
    u = db.uno("SELECT * FROM usuarios WHERE nombre=?", (usuario,)) or {"nombre": usuario, "rol": "usuario", "partida_habitual": None}
    return u


def guardar_conversacion(db: DB, usuario: str, rol: str, texto: str, sesion: str) -> None:
    db.ejecutar("INSERT INTO conversacion (ts, usuario, rol, texto, sesion) VALUES (datetime('now'),?,?,?,?)", (usuario, rol, texto, sesion))


# =============================================================================================
# Agente con IA real
# =============================================================================================
def a_bedrock(mensajes: list) -> list:
    """Mensajes en formato Anthropic (texto, tool_use, tool_result) → formato de la Converse API de Bedrock."""
    salida = []
    for m in mensajes:
        bloques = m["content"] if isinstance(m["content"], list) else [{"type": "text", "text": m["content"]}]
        contenido = []
        for b in bloques:
            t = b.get("type")
            if t == "text" and b.get("text"):
                contenido.append({"text": b["text"]})
            elif t == "tool_use":
                contenido.append({"toolUse": {"toolUseId": b["id"], "name": b["name"], "input": b.get("input", {})}})
            elif t == "tool_result":
                contenido.append({"toolResult": {"toolUseId": b["tool_use_id"], "content": [{"text": str(b.get("content", ""))}]}})
        salida.append({"role": m["role"], "content": contenido or [{"text": "."}]})
    return salida


def desde_bedrock(datos: dict) -> dict:
    """Respuesta de la Converse API → mismo formato que la API de Anthropic (content, usage, stop_reason)."""
    contenido = []
    for b in datos.get("output", {}).get("message", {}).get("content", []):
        if "text" in b:
            contenido.append({"type": "text", "text": b["text"]})
        elif "toolUse" in b:
            u = b["toolUse"]
            contenido.append({"type": "tool_use", "id": u["toolUseId"], "name": u["name"], "input": u.get("input", {})})
    uso = datos.get("usage", {})
    return {"content": contenido, "stop_reason": datos.get("stopReason"),
            "usage": {"input_tokens": uso.get("inputTokens", 0), "output_tokens": uso.get("outputTokens", 0)}}


class AgenteIA:
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, db: DB):
        self.db = db
        self.historial: dict[str, list] = {}

    def _llamar(self, sistema: str, mensajes: list) -> dict:
        if config.IA_PROVEEDOR == "bedrock":
            return self._llamar_bedrock(sistema, mensajes)
        r = requests.post(self.URL, timeout=120, headers={
            "x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": config.LLM_MODELO, "max_tokens": 16000, "system": sistema, "tools": esquemas_para_llm(),
                  "messages": mensajes, "output_config": {"effort": "medium"}})
        r.raise_for_status()
        return r.json()

    _bedrock = None

    def _cliente_bedrock(self):
        if AgenteIA._bedrock is None:
            import boto3  # solo se necesita con Bedrock activado
            extra = ({"aws_access_key_id": config.AWS_ACCESS_KEY_ID, "aws_secret_access_key": config.AWS_SECRET_ACCESS_KEY}
                     if config.AWS_ACCESS_KEY_ID and config.AWS_SECRET_ACCESS_KEY else {})
            AgenteIA._bedrock = boto3.client("bedrock-runtime", region_name=config.BEDROCK_REGION, **extra)
        return AgenteIA._bedrock

    def _llamar_bedrock(self, sistema: str, mensajes: list) -> dict:
        """Misma conversación (formato de la API de Anthropic) por la Converse API de Bedrock.
        Devuelve la respuesta traducida al formato de Anthropic, para que el resto del ciclo no cambie."""
        datos = self._cliente_bedrock().converse(
            modelId=config.BEDROCK_LLM_MODELO, system=[{"text": sistema}], messages=a_bedrock(mensajes),
            toolConfig={"tools": [{"toolSpec": {"name": t["name"], "description": t["description"],
                                                "inputSchema": {"json": t["input_schema"]}}} for t in esquemas_para_llm()]},
            inferenceConfig={"maxTokens": 4096, "temperature": 0})
        return desde_bedrock(datos)

    def procesar(self, usuario: str, texto: str, sesion: str) -> dict:
        db = self.db
        u = _contexto_usuario(db, usuario)
        obra = db.get_config("obra")
        sistema = PROMPT_SISTEMA.format(obra=obra["nombre"], comuna=obra["comuna"], region=obra["region"],
                                        hoy=D.fecha_cl(db.hoy()) + f" ({db.hoy().isoformat()})", usuario=u["nombre"], rol=u["rol"],
                                        partida_habitual=u.get("partida_habitual") or "no definida")
        ctx = Ctx(db, actor="agente", sesion=sesion, usuario=usuario)
        # El historial solo se agrega (la API valida que el inicio de la conversación no cambie). Si crece mucho,
        # se parte una conversación nueva: los datos están en la base, no en la memoria del chat.
        mensajes = self.historial.get(sesion, [])
        if len(mensajes) > 40:
            mensajes = []
        if uso_ia.tope_alcanzado(db):
            return {"respuesta": uso_ia.MENSAJE_TOPE, "pasos": [], "modo": config.etiqueta_modo(), "costo": None}
        mensajes.append({"role": "user", "content": f"[{usuario}] {texto}"})
        pasos = []
        gasto = uso_ia.Acumulador(db, "chat", sesion, config.llm_modelo())
        for _ in range(config.MAX_ITERACIONES_AGENTE):
            try:
                resp = self._llamar(sistema, mensajes)
            except Exception:
                gasto.cerrar()          # lo ya gastado en pasos anteriores queda registrado igual
                raise
            gasto.sumar(resp.get("usage", {}))
            mensajes.append({"role": "assistant", "content": resp["content"]})
            usos = [b for b in resp["content"] if b.get("type") == "tool_use"]
            pensamiento = " ".join(b.get("text", "") for b in resp["content"] if b.get("type") == "text").strip()
            if pensamiento and usos:
                registrar(db, "plan", None, None, None, [], pensamiento[:500], "agente", sesion)
                pasos.append({"tipo": "plan", "texto": pensamiento})
            if not usos:
                self.historial[sesion] = mensajes
                if not pensamiento:
                    pensamiento = ("No pude completar la respuesta (el modelo se detuvo: "
                                   f"{resp.get('stop_reason')}). Lo que alcancé a hacer quedó registrado.")
                return {"respuesta": pensamiento, "pasos": pasos, "modo": config.etiqueta_modo(), "costo": gasto.cerrar()}
            resultados = []
            for b in usos:
                res = ejecutar(ctx, b["name"], b.get("input", {}), justificacion=pensamiento[:300])
                pasos.append({"tipo": "herramienta", "herramienta": b["name"], "entrada": b.get("input", {}), "resumen": _resumen(res)})
                resultados.append({"type": "tool_result", "tool_use_id": b["id"], "content": json.dumps(res, ensure_ascii=False, default=str)[:12000]})
            mensajes.append({"role": "user", "content": resultados})
        self.historial[sesion] = mensajes
        return {"respuesta": "Me quedé sin pasos para resolver esto; dejé registrado lo que alcancé a hacer.", "pasos": pasos,
                "modo": config.etiqueta_modo(), "costo": gasto.cerrar()}


def _resumen(res: dict) -> str:
    if not isinstance(res, dict):
        return str(res)[:120]
    if "error" in res:
        return "⚠ " + res["error"]
    for k in ("clasificacion", "resultado", "estado", "riesgo", "recomendada", "solicitud_id", "disponible_neto", "factible"):
        if k in res:
            return f"{k}: {res[k]}"
    return ", ".join(list(res.keys())[:4])


# =============================================================================================
# Agente demo (sin IA): mismo set de herramientas, plan por reglas
# =============================================================================================
class AgenteDemo:
    def __init__(self, db: DB):
        self.db = db
        self.pendiente: dict[str, dict] = {}   # pregunta pendiente por sesión

    def _h(self, ctx: Ctx, pasos: list, nombre: str, args: dict, por_que: str) -> dict:
        res = ejecutar(ctx, nombre, args, justificacion=por_que)
        pasos.append({"tipo": "herramienta", "herramienta": nombre, "entrada": args, "resumen": _resumen(res), "por_que": por_que})
        return res

    def _plan(self, ctx: Ctx, pasos: list, texto: str) -> None:
        registrar(ctx.db, "plan", None, None, None, [], texto, "agente", ctx.sesion)
        pasos.append({"tipo": "plan", "texto": texto})

    def procesar(self, usuario: str, texto: str, sesion: str) -> dict:
        db = self.db
        ctx = Ctx(db, actor="agente", sesion=sesion, usuario=usuario)
        pasos: list = []
        if sesion in self.pendiente:   # respuesta a una pregunta anterior
            previo = self.pendiente.pop(sesion)
            texto = previo["texto"] + " " + texto
        intencion = detectar_intencion(texto)
        if intencion == "comparar_cotizaciones":
            return self._comparar(ctx, pasos, detectar_solicitud_id(texto))
        if intencion == "retiro_bodega":
            return self._retiro(ctx, pasos, usuario, texto)
        if intencion == "estado":
            return self._estado(ctx, pasos)
        if intencion == "plata_parada":
            return self._plata_parada(ctx, pasos)
        return self._solicitud(ctx, pasos, usuario, texto, sesion)

    # ---------------------------------------------------------------- solicitud (escenarios A y B)
    def _solicitud(self, ctx: Ctx, pasos: list, usuario: str, texto: str, sesion: str) -> dict:
        db = ctx.db
        u = _contexto_usuario(db, usuario)
        hoy = db.hoy()
        fuera: list[dict] = []
        lineas = extraer_lineas(ctx, texto, fuera)
        aviso_fuera = self._fuera_de_presupuesto(ctx, pasos, usuario, fuera)
        if not lineas:
            if aviso_fuera:
                return self._fin(pasos, aviso_fuera)
            return self._fin(pasos, "No logré identificar materiales ni cantidades. ¿Me dices qué necesitas y cuánto? "
                                    "Por ejemplo: «20 sacos de cemento pa'l jueves, moldajes lote 2».")
        for l in lineas:
            pasos.append({"tipo": "herramienta", "herramienta": "search_material_catalog", "entrada": {"texto": l["texto"]},
                          "resumen": f"{l['material']} – {l['nombre']}", "por_que": "Normalizar al catálogo de la obra"})
        partida_cod = interpretar_partida(db, texto)
        inferida = False
        if not partida_cod and u.get("partida_habitual"):
            partida_cod, inferida = u["partida_habitual"], True
        fecha = interpretar_fecha(texto, hoy)
        if not partida_cod or not fecha:
            falta = "¿para qué partida es?" if not partida_cod else "¿para qué día lo necesitas?"
            self.pendiente[sesion] = {"texto": texto}
            return self._fin(pasos, f"Entendí: " + ", ".join(f"{D.cant(l['cantidad'], l['unidad'])} de {l['nombre']}" for l in lineas) + f". Solo me falta: {falta}")
        self._plan(ctx, pasos, f"Solicitud de {usuario}: {len(lineas)} material{'es' if len(lineas) != 1 else ''} para {partida_cod}, requeridos el {D.fecha_cl(fecha)}."
                   + (" Partida inferida por su frente de trabajo." if inferida else "") +
                   " Voy a validar partida, buscar duplicados, revisar stock y comprar solo lo que falte.")

        val = self._h(ctx, pasos, "validate_work_item", {"partida_codigo": partida_cod}, "La partida debe existir y requerir suministro")
        if "error" in val or not val.get("valida_para_suministro"):
            return self._fin(pasos, f"No puedo cargar esto a {partida_cod}: {val.get('error') or val.get('advertencia')} ¿A qué partida corresponde?")

        a_registrar, duplicados, avisos = [], [], ([aviso_fuera] if aviso_fuera else [])
        for l in lineas:
            vm = self._h(ctx, pasos, "validate_work_item", {"partida_codigo": partida_cod, "material_codigo": l["material"], "cantidad": l["cantidad"]},
                         "Verificar que el material esté en la matriz de la partida")
            if not vm.get("material_en_matriz"):
                avisos.append(f"{l['nombre']} no está en la matriz de {partida_cod}; lo registro, pero queda marcado para revisión.")
            elif vm.get("control_matriz", {}).get("excede"):
                cm = vm["control_matriz"]
                avisos.append(f"Ojo: con esto {l['nombre']} supera lo presupuestado para {partida_cod} ({cm['acumulado'] + cm['nueva']:g} de {cm['limite']:g}).")
            dup = self._h(ctx, pasos, "detect_duplicate_requests", {"material_codigo": l["material"], "partida_codigo": partida_cod,
                                                                   "cantidad": l["cantidad"], "fecha_requerida": fecha.isoformat()},
                          "No comprar dos veces lo mismo")
            if dup.get("clasificacion") == "DUPLICADO":
                duplicados.append((l, dup))
            else:
                a_registrar.append({"material": l["material"], "cantidad": l["cantidad"], "fecha_requerida": fecha.isoformat()})
                if dup.get("clasificacion") == "ADICIONAL_LEGITIMO":
                    avisos.append(f"{l['nombre']}: ya había {dup['pendiente_previa']:g} pedidos; registro solo los {dup['cantidad_a_procesar']:g} adicionales.")

        partes = []
        for l, dup in duplicados:
            prev = dup["solicitudes_previas"][0]
            ref = db.uno("SELECT referencia, cantidad_reservada FROM solicitud_lineas WHERE id=?", (prev["linea"],)) or {}
            extra = (f": {ref['cantidad_reservada']:g} reservados en bodega" + (f" y el resto en {ref['referencia']}" if ref.get("referencia") else "")) if ref else ""
            partes.append(f"⚠️ {D.cant(l['cantidad'], l['unidad'])} de {l['nombre']}: **ya está pedido** por {prev['solicitante']} en {prev['solicitud']} "
                          f"para la misma partida ({dup['pendiente_previa']:g} en curso{extra}). No genero una compra nueva.")
        if not a_registrar:
            return self._fin(pasos, "\n".join(partes + avisos) + "\nSi de verdad necesitas más, dime cuánto adicional y por qué.")

        sol = self._h(ctx, pasos, "create_material_request", {"solicitante": usuario, "partida_codigo": partida_cod, "lineas": a_registrar,
                                                              "texto_original": texto}, "Registrar la necesidad confirmada")
        compras, reservas_txt = [], []
        for ln in sol.get("lineas", []):
            st = self._h(ctx, pasos, "check_available_stock", {"material_codigo": ln["material"], "fecha_requerida": fecha.isoformat()},
                         "Usar primero lo que ya hay en bodega")
            rs = self._h(ctx, pasos, "reserve_stock", {"linea_id": ln["linea_id"]}, "Reservar lo disponible para esta partida")
            nombre = db.uno("SELECT nombre, unidad FROM materiales WHERE codigo=?", (ln["material"],))
            if rs.get("reservado_ahora"):
                reservas_txt.append(f"✅ Reservé {D.cant(rs['reservado_ahora'], nombre['unidad'])} de {nombre['nombre']} que estaban libres en bodega"
                                    + (f" (hay {st['stock_reservado']:g} más, pero comprometidos con otras partidas)" if st.get("stock_reservado") else "") + ".")
            if rs.get("por_comprar"):
                compras.append({"material": ln["material"], "cantidad": rs["por_comprar"], "linea_id": ln["linea_id"], "nombre": nombre})

        if compras:
            sel = self._h(ctx, pasos, "optimize_supplier_selection", {"lineas": [{"material": c["material"], "cantidad": c["cantidad"]} for c in compras],
                                                                      "fecha_requerida": fecha.isoformat()},
                          "Elegir por costo total puesto en obra, cumpliendo la fecha")
            if not sel.get("factible"):
                partes.append(f"🚨 {sel.get('motivo')}. Dejo la alerta para buscar alternativa o mover la fecha.")
                self._h(ctx, pasos, "create_alert", {"severidad": "Crítica", "tipo": "sin_proveedor_a_tiempo", "detalle": sel.get("motivo", ""),
                                                     "accion": "Revisar fecha de la partida o ampliar proveedores", "entidad": sol["solicitud_id"]},
                        "Nadie llega a tiempo")
            else:
                for pid, det in sel["detalle_por_proveedor"].items():
                    precios = {x["material"]: x["precio"] for x in det["lineas"]}
                    lineas_oc = [{"material": c["material"], "cantidad": c["cantidad"], "precio": precios[c["material"]],
                                  "partida": partida_cod, "linea_id": c["linea_id"]} for c in compras if c["material"] in precios]
                    oc = self._h(ctx, pasos, "create_purchase_request", {"proveedor_id": pid, "lineas": lineas_oc, "fecha_entrega_estimada": det["llegada"],
                                                                         "solicitud_id": sol["solicitud_id"], "flete": det["flete"],
                                                                         "motivo": "Menor costo total puesto en obra que cumple el plazo."},
                                 "La política decide si se emite o si se pide aprobación")
                    riesgo = self._h(ctx, pasos, "evaluate_delivery_risk", {"fecha_requerida": fecha.isoformat(), "fecha_llegada": det["llegada"]},
                                     "Confirmar holgura")
                    items = ", ".join(f"{D.cant(c['cantidad'], c['nombre']['unidad'])} de {c['nombre']['nombre']}" for c in compras if c["material"] in precios)
                    nombre_p = sel["nombres_proveedores"][pid]
                    flete_txt = "despacho gratis" if not det["flete"] else f"flete {D.clp(det['flete'])}"
                    if oc.get("resultado") == "oc_emitida_por_politica":
                        partes.append(f"🛒 Compré {items} a **{nombre_p}**: {D.clp(det['neto'])} neto + {flete_txt}. "
                                      f"Llega el {D.fecha_cl(det['llegada'])} (holgura {riesgo['holgura_dias_habiles']} día{'' if abs(riesgo['holgura_dias_habiles']) == 1 else 's'}, riesgo {riesgo['riesgo']}). "
                                      f"{oc['oc_id']} emitida dentro de la política.")
                    else:
                        partes.append(f"🟠 Para {items} la mejor opción es **{nombre_p}** ({D.clp(det['neto'])} + {flete_txt}), pero supera el monto "
                                      f"de compra automática. Te dejé la aprobación lista para un toque.")
                ref = sel.get("referencia_menor_precio")
                if ref and ref["asignacion"] != sel["asignacion"]:
                    motivo = ("no llega a tiempo" if not ref["cumple_plazo"] else
                              f"puesto en obra sale {D.clp(ref['costo_total'])} por los fletes, {D.clp(ref['costo_total'] - sel['costo_total'])} más")
                    nombres = " + ".join(sorted({sel["nombres_proveedores"].get(p, p) for p in ref["asignacion"].values()}))
                    partes.append(f"Descarté la opción de menor precio unitario ({nombres}) porque {motivo}.")
        respuesta = "\n".join(reservas_txt + partes + avisos) or f"Registré {sol['solicitud_id']}."
        return self._fin(pasos, f"Listo, {usuario.split()[0]}. Registré {sol['solicitud_id']} para {partida_cod}.\n" + respuesta)

    # ---------------------------------------------------------------- comparar cotizaciones (escenario C)
    def _comparar(self, ctx: Ctx, pasos: list, sol_id: str | None) -> dict:
        if not sol_id:
            return self._fin(pasos, "¿De qué solicitud? Dime el número, por ejemplo SOL-0018.")
        self._plan(ctx, pasos, f"Comparar cotizaciones de {sol_id}: primero plazo y especificación, después costo total puesto en obra.")
        r = self._h(ctx, pasos, "compare_quotations", {"solicitud_id": sol_id}, "Elegir la cotización que cumple y cuesta menos en total")
        if "error" in r:
            return self._fin(pasos, r["error"])
        filas = []
        for c in r["cotizaciones"]:
            estado = "✅ cumple" if c["valida"] else ("❌ llega tarde" if not c["cumple_plazo"] else "❌ " + ("vencida" if c["vencida"] else "incompleta o con diferencias"))
            filas.append(f"- {c['cotizacion']} {c['proveedor']}: {D.clp(c['neto'])} neto + flete {D.clp(c['flete'])} = **{D.clp(c['neto_mas_flete'])}**, "
                         f"llega {D.fecha_cl(c['fecha_llegada'])} → {estado}")
        if not r["recomendada"]:
            return self._fin(pasos, "Ninguna cotización cumple:\n" + "\n".join(filas))
        elegida = next(c for c in r["cotizaciones"] if c["cotizacion"] == r["recomendada"])
        barata = next(c for c in r["cotizaciones"] if c["cotizacion"] == r["menor_precio_unitario"])
        oc = self._h(ctx, pasos, "create_purchase_request", {"proveedor_id": elegida["proveedor_id"], "lineas": [
            {"material": l["material"], "cantidad": l["cantidad"], "precio": l["precio"]} for l in elegida["lineas"]],
            "fecha_entrega_estimada": elegida["fecha_llegada"], "solicitud_id": sol_id, "flete": elegida["flete"],
            "motivo": f"Cotización {elegida['cotizacion']}: cumple plazo; {barata['cotizacion']} es más barata por unidad pero no cumple."},
            "Adjudicar según política")
        txt = (f"Comparé {len(r['cotizaciones'])} cotizaciones de {sol_id} (se necesita el {D.fecha_cl(r['fecha_requerida'])}):\n" + "\n".join(filas) +
               f"\n\n**Recomiendo {elegida['proveedor']}** ({elegida['cotizacion']}).")
        if barata["cotizacion"] != elegida["cotizacion"]:
            txt += (f" {barata['proveedor']} tiene el menor precio unitario ({D.clp(barata['neto'])} neto), pero llega el "
                    f"{D.fecha_cl(barata['fecha_llegada'])}: la cuadrilla quedaría esperando.")
        txt += ("\n🟠 La compra supera el monto automático: te dejé la aprobación lista." if oc.get("resultado") == "requiere_aprobacion"
                else f"\n🛒 {oc.get('oc_id')} emitida dentro de la política.")
        return self._fin(pasos, txt)

    # ---------------------------------------------------------------- retiro de bodega (escenario E)
    def _retiro(self, ctx: Ctx, pasos: list, usuario: str, texto: str) -> dict:
        db = ctx.db
        lineas = extraer_lineas(ctx, texto)
        partida_cod = interpretar_partida(db, texto)
        if not lineas or not partida_cod:
            return self._fin(pasos, "¿Qué material, cuánto y para qué partida? Ej.: «saqué 20 sacos de cemento pa la albañilería del bloque A».")
        self._plan(ctx, pasos, f"Retiro de bodega informado por {usuario}: validar que el material esté autorizado para {partida_cod}.")
        msgs = []
        for l in lineas:
            r = self._h(ctx, pasos, "register_warehouse_exit", {"material_codigo": l["material"], "cantidad": l["cantidad"],
                                                                "partida_destino": partida_cod, "responsable": usuario}, "Controlar destino del material")
            if r.get("resultado") == "salida_registrada":
                msgs.append(f"✅ Registré la salida de {D.cant(l['cantidad'], l['unidad'])} de {l['nombre']} a {partida_cod}.")
            else:
                msgs.append(f"⛔ Bloqueé la salida de {D.cant(l['cantidad'], l['unidad'])} de {l['nombre']} a {partida_cod}: " + "; ".join(r.get("motivo", [])) +
                            ". Le pedí autorización al jefe de terreno" + (f" para tomarlo de la reserva de {r['partida_origen_propuesta']}" if r.get("partida_origen_propuesta") else "") +
                            ". Apenas apruebe, queda registrado.")
        return self._fin(pasos, "\n".join(msgs))

    def _estado(self, ctx: Ctx, pasos: list) -> dict:
        db = ctx.db
        al = db.q("SELECT severidad, detalle FROM alertas WHERE estado='abierta' ORDER BY CASE severidad WHEN 'Crítica' THEN 0 WHEN 'Alta' THEN 1 ELSE 2 END LIMIT 5")
        dec = db.uno("SELECT COUNT(*) n FROM autorizaciones WHERE estado='pendiente'")["n"]
        txt = f"Hoy {D.fecha_cl(db.hoy())}: {len(al)} alertas principales y {dec} decisiones esperando un toque.\n" + "\n".join(f"- [{a['severidad']}] {a['detalle']}" for a in al)
        return self._fin(pasos, txt)

    def _plata_parada(self, ctx: Ctx, pasos: list) -> dict:
        self._plan(ctx, pasos, "Pregunta por plata parada. Voy a mirar la cámara de bodega, cruzar lo que no se mueve con arriendos, "
                               "partidas y stock, ejecutar lo que permite la política y dejar el resto como decisión de un toque.")
        self._h(ctx, pasos, "check_site_cameras", {}, "Foto de hoy y días sin movimiento por punto vigilado")
        r = self._h(ctx, pasos, "find_idle_money", {}, "Cruzar lo quieto con tarifas de arriendo, partidas terminadas y precios")
        if not r["arriendos"] and not r["materiales"]:
            return self._fin(pasos, "Hoy no veo plata parada: los equipos arrendados se están usando y el material de bodega se mueve. 👍")
        lineas_a, lineas_m = [], []
        for i in r["arriendos"]:
            res = self._h(ctx, pasos, "request_rental_return", {"arriendo_id": i["id"]},
                          "Dentro de política si la partida terminó y hay evidencia; si no, decisión de un toque")
            q = f"{i['cantidad']:g} × {i['nombre']}" if i["cantidad"] != 1 else i["nombre"].capitalize()
            base = f"**{q}** ({i['id']}): {i['motivo']}; {i['evidencia']} → **{D.clp(i['monto'])}**."
            if res.get("resultado") == "retiro_solicitado_por_politica":
                lineas_a.append(f"✅ {base} Ya pedí el retiro a {i['proveedor']} (dentro de la política): dejamos de pagar {D.clp(i['por_dia'])}/día.")
            elif i["accion"] == "confirmar_y_retirar":
                lineas_a.append(f"👆 {base} Confírmalo con un toque (o en el recorrido de hoy) y pido el retiro.")
            else:
                lineas_a.append(f"👆 {base} Como la partida sigue abierta, no lo devuelvo solo: te dejé la decisión de un toque.")
        for i in r["materiales"]:
            self._h(ctx, pasos, "flag_idle_material", {"material_codigo": i["id"]}, "Avisar con la acción que corresponde")
            base = f"**{D.cant(i['cantidad'], i['unidad'])} de {i['nombre']}** ({D.clp(i['monto'])}): {i['evidencia']}."
            if i["accion"] == "frenar_compra":
                lineas_m.append(f"⚠️ {base} Y hay compra en curso ({', '.join(i['compras_en_curso'])}): usen primero lo de bodega.")
            elif i["accion"] == "usar_antes_de_comprar":
                lineas_m.append(f"📦 {base} Lo necesita {i['usos'][0]['codigo']} ({i['usos'][0]['nombre']}): lo descuento antes de comprar.")
            else:
                lineas_m.append(f"📦 {base} Ninguna partida activa lo usa: propongo devolverlo o trasladarlo.")
        total = r["gasto_arriendos"] + r["capital_materiales"]
        txt = f"💰 **Hoy hay {D.clp(total)} parados en la obra.**\n"
        if lineas_a:
            txt += f"\n**Arriendos pagados sin uso: {D.clp(r['gasto_arriendos'])}** (y siguen costando {D.clp(r['gasto_por_dia'])} por día)\n" + "\n".join(f"- {l}" for l in lineas_a) + "\n"
        if lineas_m:
            txt += f"\n**Material quieto: {D.clp(r['capital_materiales'])}** (no es pérdida, es plata detenida)\n" + "\n".join(f"- {l}" for l in lineas_m) + "\n"
        txt += "\nLa foto de la cámara de bodega con cada punto marcado está en el panel."
        return self._fin(pasos, txt)

    def _fuera_de_presupuesto(self, ctx: Ctx, pasos: list, usuario: str, fuera: list[dict]) -> str:
        """Material pedido que no está en el presupuesto de la obra: no se inventa código ni precio; se deja a quien corresponde."""
        if not fuera:
            return ""
        items = ", ".join(f"«{f['texto']}»" for f in fuera)
        for f in fuera:
            pasos.append({"tipo": "herramienta", "herramienta": "search_material_catalog", "entrada": {"texto": f["texto"]},
                          "resumen": "sin coincidencias en el presupuesto", "por_que": "Normalizar al catálogo de la obra"})
        self._h(ctx, pasos, "create_alert", {
            "severidad": "Media", "tipo": "material_fuera_presupuesto",
            "detalle": f"{usuario} pidió {items}, que no está en el presupuesto de la obra.",
            "accion": "Estudios: confirmar si corresponde a una partida y agregarlo al presupuesto. Adquisiciones: cotizarlo.",
            "entidad": items[:120]}, "Un material sin código ni precio en el presupuesto no se compra a ciegas")
        return (f"⚠️ No encuentro {items} en el presupuesto de la obra. No invento códigos ni precios: "
                "dejé el aviso a Estudios y Adquisiciones para que lo agreguen o lo coticen, y te aviso apenas esté.")

    def _fin(self, pasos: list, texto: str) -> dict:
        return {"respuesta": texto, "pasos": pasos, "modo": config.etiqueta_modo()}


# =============================================================================================
_agentes: dict[str, object] = {}


def procesar_mensaje(db: DB, usuario: str, texto: str, sesion: str = "web") -> dict:
    clave = f"{'ia' if config.modo_ia_activo() else 'demo'}:{db.ruta}"
    if clave not in _agentes:
        _agentes[clave] = AgenteIA(db) if config.modo_ia_activo() else AgenteDemo(db)
    agente = _agentes[clave]
    guardar_conversacion(db, usuario, "usuario", texto, sesion)
    registrar(db, "percepcion", "mensaje", {"usuario": usuario, "texto": texto}, None, [], "Mensaje recibido por el canal", usuario, sesion)
    try:
        res = agente.procesar(usuario, texto, sesion)
    except requests.RequestException as e:
        res = {"respuesta": f"No pude conectarme al modelo de IA ({e}). Revisa la clave o usa el modo demo.", "pasos": [], "modo": config.etiqueta_modo()}
    guardar_conversacion(db, "FAENA AI", "agente", res["respuesta"], sesion)
    registrar(db, "respuesta", None, None, {"texto": res["respuesta"][:1000]}, [], "Respuesta al usuario", "agente", sesion)
    return res
