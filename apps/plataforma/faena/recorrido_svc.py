"""
Puente entre el módulo de visión (recorrido/recorrido.py) y el agente FAENA:
- arma "lo esperado" desde la base de datos;
- analiza un video grabado o cuadros enviados en vivo desde el celular;
- convierte las diferencias en alertas y actúa según la política (pide retiros, programa conteos ciegos).
"""
from __future__ import annotations

import threading
import uuid
from datetime import date
from pathlib import Path

import cv2
import numpy as np

from . import config, uso_ia
from . import dominio as D
from .db import DB
from .eventos import registrar
from .herramientas import crear_alerta, crear_autorizacion
from .recorrido import recorrido as R

CARPETA = config.RAIZ / "datos" / "recorridos"
# Vocabulario del módulo de visión ↔ catálogo de la obra (solo materiales que se controlan por recorrido)
VISION_A_CATALOGO = {"MAT-001": ("saco de cemento", "sacos"), "MAT-010": ("plancha OSB", "planchas")}


def _motor():
    if config.VISION_PROVEEDOR == "bedrock":
        return R.VisionBedrock(config.BEDROCK_MODELO, config.VISION_LADO, config.BEDROCK_REGION,
                               config.AWS_ACCESS_KEY_ID, config.AWS_SECRET_ACCESS_KEY)
    if config.VISION_PROVEEDOR == "anthropic" and config.ANTHROPIC_API_KEY:
        return R.VisionAnthropic(config.VISION_MODELO, config.VISION_LADO)
    return R.VisionMock(Path(R.__file__).with_name("mock_respuestas_demo.json"))


def construir_esperado(db: DB) -> dict:
    from .herramientas import stock_fisico
    esperado = {
        "obra": db.get_config("obra")["nombre"], "hoy": db.hoy().isoformat(),
        "politica": {"dias_gracia_arriendo": db.politica().get("dias_gracia_arriendo", 2)},
        "partidas": db.q("SELECT codigo, nombre, estado, fecha_termino FROM partidas"),
        "arriendos": db.q("SELECT id, tipo, cantidad, zona, partida, proveedor, tarifa_diaria FROM arriendos WHERE estado='activo'"),
        "stock_por_zona": [],
    }
    for cod, (tipo, unidad) in VISION_A_CATALOGO.items():
        q = stock_fisico(db, cod)
        if q > 0:
            esperado["stock_por_zona"].append({"zona": "BODEGA", "tipo": tipo, "unidad": unidad, "cantidad_sistema": q, "material": cod})
    return esperado


def _actuar(db: DB, alertas: list[dict], rid: str, evidencias: dict) -> list[dict]:
    """Convierte alertas del recorrido en alertas de la obra y acciones dentro de la política."""
    acciones = []
    for a in alertas:
        fotos = [f"/recorridos/{rid}/{evidencias.get(a['zona'], [])[i]}" for i in a.get("fotos", [])
                 if i < len(evidencias.get(a["zona"], []))]
        detalle, accion = a["detalle"], a["accion_sugerida"]
        if a["tipo"] == "equipo_arrendado_ocioso":
            arr = next((x for x in db.q("SELECT * FROM arriendos WHERE estado='activo' AND zona=?", (a["zona"],))
                        if x["tipo"].split()[0].lower() in detalle.lower()), None)
            if arr:
                pol = db.politica()
                crear_autorizacion(db, "retiro_arriendo", "politica", f"Retiro de {arr['cantidad']:g} × {arr['tipo']} ({arr['id']})",
                                   f"Confirmado sin uso en el recorrido {rid}. Solicitud de retiro enviada a {arr['proveedor']} según política.",
                                   {"arriendo_id": arr["id"], "recorrido": rid}, "agente", "politica", estado="aprobada_por_politica",
                                   resuelto_por=f"Política firmada por {pol.get('firmada_por')}")
                db.ejecutar("UPDATE arriendos SET estado='retiro_solicitado' WHERE id=?", (arr["id"],))
                db.ejecutar("UPDATE autorizaciones SET estado='resuelta_por_evidencia', resuelto_por='Recorrido', resuelto_en=? "
                            "WHERE tipo='retiro_arriendo' AND estado='pendiente' AND payload LIKE ?", (db.hoy().isoformat(), f'%"{arr["id"]}"%'))
                db.ejecutar("UPDATE alertas SET estado='resuelta' WHERE clave=?", (f"arrdoc:{arr['id']}",))
                registrar(db, "accion", "solicitar_retiro_arriendo", {"arriendo": arr["id"]},
                          {"correo": f"Estimados {arr['proveedor']}: solicitamos el retiro de {arr['cantidad']:g} {arr['tipo']} de la obra (simulado)."},
                          [arr["id"], rid], "Equipo confirmado sin uso con evidencia; dentro de política", "agente")
                accion = f"✅ Ya pedí el retiro a {arr['proveedor']} (dentro de la política). Al llegar la guía de retiro, reviso que no lo sigan cobrando."
                acciones.append({"tipo": "retiro_solicitado", "arriendo": arr["id"]})
        elif a["tipo"] == "diferencia_stock":
            accion = "📋 Programé un conteo ciego de este material para hoy (el bodeguero no verá la cantidad esperada)."
            acciones.append({"tipo": "conteo_ciego_programado", "detalle": detalle})
        crear_alerta(db, {"Crítica": "Crítica", "Alta": "Alta"}.get(a["severidad"], "Media"), a["tipo"], f"[Recorrido] {detalle}", accion,
                     a["zona"], f"rec:{a['tipo']}:{a['zona']}:{detalle[:60]}", origen="recorrido",
                     costo=a.get("costo_estimado_clp", 0), evidencia=fotos)
    return acciones


def _finalizar(db: DB, rid: str, inventario: dict, grupos: dict, motor_nombre: str,
               costo: dict | None = None, fotos_sin_zona: int = 0) -> dict:
    esperado = construir_esperado(db)
    # Una zona cuyo análisis falló (sin internet, error de API) NO se interpreta como "no hay nada":
    # se informa aparte para no generar alertas falsas de equipos o materiales faltantes.
    con_error = {z: v.get("error") for z, v in inventario.items() if v.get("error")}
    validas = {z: v for z, v in inventario.items() if not v.get("error")}
    alertas = R.cruzar(validas, esperado, db.hoy(), db.politica().get("tolerancia_recorrido", 0.3))
    salida = CARPETA / rid
    evidencias = R.guardar_evidencias(grupos, salida)
    from . import nube
    for ps in evidencias.values():
        for p in ps:
            nube.encolar(db, salida / p, "recorrido", db.hoy().isoformat(), rid)
    acciones = _actuar(db, alertas, rid, evidencias)
    resultado = {"recorrido": rid, "motor_vision": motor_nombre, "es_demo": "mock" in motor_nombre, "zonas": list(validas),
                 "zonas_con_error": con_error, "costo": costo, "fotos_sin_zona": fotos_sin_zona,
                 "inventario": inventario, "alertas": alertas, "acciones": acciones,
                 "plata_detenida": sum(a.get("costo_estimado_clp", 0) for a in alertas),
                 "evidencias": {z: [f"/recorridos/{rid}/{p}" for p in ps] for z, ps in evidencias.items()}}
    registrar(db, "percepcion", "analyze_site_walk", {"recorrido": rid, "zonas": list(inventario)},
              {"alertas": len(alertas), "acciones": acciones, "costo": costo}, [rid], f"Recorrido analizado con {motor_nombre}", "agente")
    return resultado


TOPE_FOTOS = "No se analizó: se alcanzó el tope de fotos del recorrido (FAENA_VISION_FOTOS_RECORRIDO)."


def zonas_obra(db: DB) -> list[str]:
    """Zonas que se pueden elegir sin cartel QR: las de la obra (arriendos, cámaras) y las de los carteles."""
    zonas = {r["zona"].upper() for r in db.q("SELECT DISTINCT zona FROM arriendos WHERE zona IS NOT NULL AND zona<>''")}
    zonas |= {"BODEGA", "BLOQUE-A", "BLOQUE-B-LOSA", "BLOQUE-C", "ACOPIO-ARIDOS"}   # los de docs/carteles_zonas_QR.pdf
    return sorted(zonas)


def _espaciados(lista: list, n: int) -> list:
    if n >= len(lista):
        return lista
    if n <= 0:
        return []
    idx = np.linspace(0, len(lista) - 1, n).round().astype(int)
    return [lista[k] for k in sorted(set(idx))]


def _analizar_con_gasto(db: DB, motor, zona: str, lista: list, gasto: "uso_ia.Acumulador") -> dict:
    try:
        res = motor.analizar(zona, lista)
    except Exception as e:
        return {"zona": zona, "objetos": [], "error": str(e)}
    gasto.sumar(res.pop("_uso", {}) or {}, fotos=len(lista))
    return res


def analizar_video(db: DB, ruta_video: Path, rid: str | None = None, zona: str | None = None) -> dict:
    """zona: la zona elegida a mano para las partes del video sin cartel QR (si no se elige, esas partes no se analizan)."""
    rid = rid or f"REC-{db.hoy():%Y%m%d}-{uuid.uuid4().hex[:4]}"
    cuadros = R.extraer_cuadros(ruta_video, 1.5, 60.0, 6.0)
    zona = (zona or "").strip().upper() or None
    if zona:
        for c in cuadros:
            if c.zona == R.ZONA_SIN_QR:
                c.zona = zona
    sin_zona = sum(1 for c in cuadros if c.zona == R.ZONA_SIN_QR)
    grupos = {z: l for z, l in R.agrupar_por_zona(cuadros, config.VISION_FOTOS_ZONA).items() if z != R.ZONA_SIN_QR}
    motor = _motor()
    if "mock" not in motor.nombre and uso_ia.tope_alcanzado(db):
        return {"error": uso_ia.MENSAJE_TOPE}
    cupos = D.repartir_fotos({z: len(l) for z, l in grupos.items()}, config.VISION_FOTOS_ZONA, config.VISION_FOTOS_RECORRIDO)
    gasto = uso_ia.Acumulador(db, "recorrido", rid, getattr(motor, "modelo", "mock"))
    inventario = {}
    for z, lista in grupos.items():
        grupos[z] = _espaciados(lista, cupos[z])
        inventario[z] = (_analizar_con_gasto(db, motor, z, grupos[z], gasto) if grupos[z]
                         else {"zona": z, "objetos": [], "error": TOPE_FOTOS})
    return _finalizar(db, rid, inventario, grupos, motor.nombre, gasto.cerrar(), sin_zona)


# ------------------------------------------------------------------------------------------
# Recorrido EN VIVO desde el celular (la página /captura envía un cuadro cada 1–2 s)
# ------------------------------------------------------------------------------------------
class SesionVivo:
    def __init__(self, db: DB):
        self.db = db
        self.id = f"VIVO-{uuid.uuid4().hex[:6]}"
        self.zona_actual = R.ZONA_SIN_QR
        self.cuadros: dict[str, list[R.Cuadro]] = {}
        self.inventario: dict[str, dict] = {}
        self.analizando: set[str] = set()
        self.motor = _motor()
        self.n = 0
        self.lock = threading.Lock()
        self.ultimo_mini = None
        self.detector = cv2.QRCodeDetector()
        self.gasto = uso_ia.Acumulador(db, "recorrido", self.id, getattr(self.motor, "modelo", "mock"))
        self.fotos_enviadas = 0

    def fijar_zona(self, zona: str) -> dict:
        """Zona elegida a mano en el celular (cuando no hay cartel QR). Funciona igual que leer un cartel."""
        zona = (zona or "").strip().upper()
        if not zona:
            return {"error": "Falta la zona"}
        with self.lock:
            cambio = self.zona_actual if zona != self.zona_actual else None
            self.zona_actual = zona
            self.ultimo_mini = None
        if cambio and cambio != R.ZONA_SIN_QR and cambio not in self.inventario:
            threading.Thread(target=self._analizar_zona, args=(cambio,), daemon=True).start()
        return self.estado()

    def agregar(self, jpeg: bytes) -> dict:
        img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return {"error": "imagen inválida"}
        zona = R.leer_qr(self.detector, img)
        cambio = None
        with self.lock:
            if zona and zona != self.zona_actual:
                cambio, self.zona_actual = self.zona_actual, zona
            if R.nitidez(img) >= 40:
                mini = R.miniatura(img)
                if self.ultimo_mini is None or float(np.mean(cv2.absdiff(mini, self.ultimo_mini))) >= 4.0:
                    self.cuadros.setdefault(self.zona_actual, []).append(R.Cuadro(self.n, 0.0, self.zona_actual, img))
                    self.ultimo_mini = mini
            self.n += 1
        if cambio and cambio != R.ZONA_SIN_QR and cambio not in self.inventario:
            threading.Thread(target=self._analizar_zona, args=(cambio,), daemon=True).start()
        return self.estado()

    def _analizar_zona(self, zona: str) -> None:
        with self.lock:
            if zona in self.analizando or zona in self.inventario:
                return
            self.analizando.add(zona)
            lista = R.agrupar_por_zona(self.cuadros.get(zona, []), config.VISION_FOTOS_ZONA).get(zona, [])
            cupo = max(0, config.VISION_FOTOS_RECORRIDO - self.fotos_enviadas)
            lista = _espaciados(lista, cupo)
            self.fotos_enviadas += len(lista)
        try:
            if not lista:
                self.inventario[zona] = ({"zona": zona, "objetos": [], "error": TOPE_FOTOS} if cupo == 0
                                         else {"zona": zona, "objetos": []})
            elif "mock" not in self.motor.nombre and uso_ia.tope_alcanzado(self.db):
                self.inventario[zona] = {"zona": zona, "objetos": [], "error": uso_ia.MENSAJE_TOPE}
            else:
                self.inventario[zona] = _analizar_con_gasto(self.db, self.motor, zona, lista, self.gasto)
        finally:
            self.analizando.discard(zona)

    def terminar(self) -> dict:
        for z in list(self.cuadros):
            if z != R.ZONA_SIN_QR and z not in self.inventario:
                self._analizar_zona(z)
        grupos = {z: R.agrupar_por_zona(c, config.VISION_FOTOS_ZONA).get(z, []) for z, c in self.cuadros.items() if z in self.inventario}
        return _finalizar(self.db, self.id, self.inventario, grupos, self.motor.nombre, self.gasto.cerrar(),
                          len(self.cuadros.get(R.ZONA_SIN_QR, [])))

    def estado(self) -> dict:
        return {"id": self.id, "zona_actual": self.zona_actual, "cuadros_recibidos": self.n,
                "cuadros_por_zona": {z: len(c) for z, c in self.cuadros.items()},
                "zonas_analizadas": list(self.inventario), "analizando": list(self.analizando), "motor": self.motor.nombre,
                "fotos_enviadas_ia": self.fotos_enviadas, "tope_fotos": config.VISION_FOTOS_RECORRIDO,
                "costo": self.gasto.resumen()}


SESIONES_VIVO: dict[str, SesionVivo] = {}
