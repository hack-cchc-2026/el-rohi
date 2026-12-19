"""
Fórmulas del dominio FAENA AI.

Regla de oro: el LLM interpreta y explica; estas funciones calculan.
Son funciones puras (sin base de datos ni red) y están cubiertas por tests.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, field
from datetime import date, timedelta

IVA = 0.19

# Feriados de Chile relevantes para la demo (ampliar o reemplazar por un servicio oficial en producción).
FERIADOS_CL = {
    date(2026, 12, 8), date(2026, 12, 25), date(2027, 1, 1), date(2027, 4, 2), date(2027, 4, 3),
    date(2027, 5, 1), date(2027, 5, 21),
}


# ---------------------------------------------------------------------------------------------
# Formatos
# ---------------------------------------------------------------------------------------------
def clp(monto: float) -> str:
    """$1.234.567"""
    signo = "-" if monto < 0 else ""
    return f"{signo}${abs(int(round(monto))):,}".replace(",", ".")


PLURALES = {"saco": "sacos", "plancha": "planchas", "unidad": "unidades", "barra": "barras", "rollo": "rollos", "tira": "tiras",
            "tineta": "tinetas", "par": "pares", "bolsa": "bolsas", "tambor": "tambores",
            "caja": "cajas", "bidon": "bidones"}


def cant(q: float, unidad: str) -> str:
    """'20 sacos', '1 saco', '10 kg'"""
    u = unidad if abs(q - 1) < 1e-9 else PLURALES.get(unidad, unidad)
    return f"{q:g} {u}"


def fecha_cl(d: date | str | None) -> str:
    if d is None:
        return "—"
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return d.strftime("%d/%m/%Y")


def rut_dv(cuerpo: int) -> str:
    """Dígito verificador de un RUT chileno (módulo 11)."""
    s, m = 0, 2
    for c in reversed(str(cuerpo)):
        s += int(c) * m
        m = 2 if m == 7 else m + 1
    r = 11 - (s % 11)
    return "0" if r == 11 else "K" if r == 10 else str(r)


def rut_valido(rut: str) -> bool:
    rut = rut.replace(".", "").replace("-", "").upper()
    if len(rut) < 2 or not rut[:-1].isdigit():
        return False
    return rut_dv(int(rut[:-1])) == rut[-1]


# ---------------------------------------------------------------------------------------------
# Días hábiles
# ---------------------------------------------------------------------------------------------
def es_habil(d: date, feriados: set[date] = FERIADOS_CL) -> bool:
    return d.weekday() < 5 and d not in feriados


def sumar_dias_habiles(inicio: date, n: int, feriados: set[date] = FERIADOS_CL) -> date:
    d = inicio
    contados = 0
    while contados < n:
        d += timedelta(days=1)
        if es_habil(d, feriados):
            contados += 1
    return d


def dias_habiles_entre(desde: date, hasta: date, feriados: set[date] = FERIADOS_CL) -> int:
    """Días hábiles desde 'desde' (excluido) hasta 'hasta' (incluido). Negativo si hasta < desde."""
    if hasta == desde:
        return 0
    paso = 1 if hasta > desde else -1
    d, n = desde, 0
    while d != hasta:
        d += timedelta(days=paso)
        if es_habil(d, feriados):
            n += paso
    return n


# ---------------------------------------------------------------------------------------------
# Stock y cantidades (B.5.1 – B.5.3)
# ---------------------------------------------------------------------------------------------
def disponible_neto(stock_fisico: float, stock_reservado: float,
                    oc_pendientes: list[tuple[float, date | None]], fecha_requerida: date) -> dict:
    """
    disponible_neto = físico − reservado + OC pendientes con entrega CONFIRMADA ≤ fecha requerida − 1 día hábil.
    Las cotizaciones no suman. Las OC sin fecha confirmada no suman (se informan aparte).
    """
    limite = fecha_requerida - timedelta(days=1)
    while not es_habil(limite):
        limite -= timedelta(days=1)
    en_plazo = sum(c for c, f in oc_pendientes if f is not None and f <= limite)
    sin_confirmar = sum(c for c, f in oc_pendientes if f is None)
    tardias = sum(c for c, f in oc_pendientes if f is not None and f > limite)
    libre_bodega = max(0.0, stock_fisico - stock_reservado)
    return {
        "stock_fisico": stock_fisico,
        "stock_reservado": stock_reservado,
        "libre_en_bodega": libre_bodega,
        "oc_en_plazo": en_plazo,
        "oc_sin_confirmar": sin_confirmar,
        "oc_tardias": tardias,
        "disponible_neto": libre_bodega + en_plazo,
    }


def cantidad_a_comprar(solicitada: float, disponible_asignable: float) -> float:
    return max(0.0, solicitada - max(0.0, disponible_asignable))


def control_matriz(acumulado: float, nueva: float, presupuestada: float, perdida: float) -> dict:
    limite = presupuestada * (1 + perdida)
    return {"acumulado": acumulado, "nueva": nueva, "limite": limite,
            "excede": (acumulado + nueva) > limite + 1e-9}


# ---------------------------------------------------------------------------------------------
# Duplicados (B.5.5, nivel "por reglas")
# ---------------------------------------------------------------------------------------------
def clasificar_duplicado(cantidad_nueva: float, pendiente_previa: float, misma_partida: bool,
                         dias_entre_fechas: int, previa_abierta: bool, ventana_dias: int = 7) -> dict:
    if not (misma_partida and previa_abierta and abs(dias_entre_fechas) <= ventana_dias) or pendiente_previa <= 0:
        return {"clasificacion": "NUEVA", "cantidad_a_procesar": cantidad_nueva}
    if cantidad_nueva <= pendiente_previa:
        return {"clasificacion": "DUPLICADO", "cantidad_a_procesar": 0.0}
    return {"clasificacion": "ADICIONAL_LEGITIMO", "cantidad_a_procesar": cantidad_nueva - pendiente_previa}


# ---------------------------------------------------------------------------------------------
# Holgura y riesgo (B.5.6)
# ---------------------------------------------------------------------------------------------
def fecha_llegada_estimada(hoy: date, dias_aprobacion: int, plazo_proveedor: int, dias_transporte: int = 0) -> date:
    return sumar_dias_habiles(hoy, dias_aprobacion + plazo_proveedor + dias_transporte)


def holgura_dias(fecha_requerida: date, fecha_llegada: date) -> int:
    return dias_habiles_entre(fecha_llegada, fecha_requerida)


def clasificar_riesgo(holgura: int) -> str:
    if holgura < 0:
        return "Crítico"
    if holgura <= 2:
        return "Alto"
    if holgura <= 5:
        return "Medio"
    return "Bajo"


# ---------------------------------------------------------------------------------------------
# Costo total puesto en obra y selección de proveedores (B.5.7)
# ---------------------------------------------------------------------------------------------
def distancia_km(lat1: float, lon1: float, lat2: float, lon2: float, sinuosidad: float = 1.3) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a)) * sinuosidad


def flete(monto_neto: float, distancia: float, flete_fijo: float, flete_km: float,
          despacho_gratis_desde: float | None) -> float:
    if despacho_gratis_desde is not None and monto_neto >= despacho_gratis_desde:
        return 0.0
    return flete_fijo + flete_km * distancia


@dataclass
class Oferta:
    proveedor_id: str
    material: str
    precio_unitario: float
    plazo_dias: int
    capacidad: float
    cumple_especificacion: bool = True


@dataclass
class DatosProveedor:
    proveedor_id: str
    nombre: str
    distancia_km: float
    flete_fijo: float
    flete_km: float
    despacho_gratis_desde: float | None
    cumplimiento: float  # 0..1 % entregas a tiempo


@dataclass
class Linea:
    material: str
    cantidad: float


@dataclass
class ResultadoSeleccion:
    factible: bool
    asignacion: dict[str, str] = field(default_factory=dict)       # material -> proveedor
    costo_total: float = 0.0
    detalle_por_proveedor: dict = field(default_factory=dict)
    fecha_llegada: date | None = None
    motivo: str = ""


def _evaluar(asig: dict[str, str], lineas: list[Linea], ofertas: dict[tuple[str, str], Oferta],
             provs: dict[str, DatosProveedor], hoy: date, dias_aprobacion: int) -> ResultadoSeleccion:
    por_prov: dict[str, dict] = {}
    llegada_max = hoy
    for ln in lineas:
        p = asig[ln.material]
        of = ofertas[(p, ln.material)]
        d = por_prov.setdefault(p, {"neto": 0.0, "lineas": [], "plazo": 0})
        d["neto"] += of.precio_unitario * ln.cantidad
        d["lineas"].append({"material": ln.material, "cantidad": ln.cantidad, "precio": of.precio_unitario})
        d["plazo"] = max(d["plazo"], of.plazo_dias)
    total = 0.0
    for p, d in por_prov.items():
        dp = provs[p]
        d["flete"] = flete(d["neto"], dp.distancia_km, dp.flete_fijo, dp.flete_km, dp.despacho_gratis_desde)
        d["total"] = d["neto"] + d["flete"]
        d["llegada"] = fecha_llegada_estimada(hoy, dias_aprobacion, d["plazo"])
        llegada_max = max(llegada_max, d["llegada"])
        total += d["total"]
    return ResultadoSeleccion(True, dict(asig), total, por_prov, llegada_max)


def optimizar_seleccion(lineas: list[Linea], ofertas: list[Oferta], provs: list[DatosProveedor],
                        fecha_requerida: date, hoy: date, dias_aprobacion: int = 1,
                        penalizacion_riesgo: float = 0.0, max_combinaciones: int = 100_000) -> dict:
    """
    Asigna cada línea a un proveedor minimizando el costo total puesto en obra
    (precio + flete por proveedor usado) con restricciones duras de plazo, especificación y capacidad.
    Enumeración exacta (casos de obra: pocas líneas y pocos proveedores).
    penalizacion_riesgo: CLP adicionales por cada punto porcentual de incumplimiento histórico (explícito).
    """
    idx_of = {(o.proveedor_id, o.material): o for o in ofertas}
    provs_d = {p.proveedor_id: p for p in provs}
    candidatos: dict[str, list[str]] = {}
    descartes: list[dict] = []
    for ln in lineas:
        lista = []
        for o in ofertas:
            if o.material != ln.material:
                continue
            llegada = fecha_llegada_estimada(hoy, dias_aprobacion, o.plazo_dias)
            if not o.cumple_especificacion:
                descartes.append({"proveedor": o.proveedor_id, "material": ln.material, "motivo": "no cumple especificación"})
            elif o.capacidad < ln.cantidad:
                descartes.append({"proveedor": o.proveedor_id, "material": ln.material, "motivo": "capacidad insuficiente"})
            elif llegada > fecha_requerida:
                descartes.append({"proveedor": o.proveedor_id, "material": ln.material,
                                  "motivo": f"llega {fecha_cl(llegada)}, después de lo requerido ({fecha_cl(fecha_requerida)})"})
            else:
                lista.append(o.proveedor_id)
        candidatos[ln.material] = lista

    sin_opcion = [m for m, l in candidatos.items() if not l]
    combos = math.prod(len(v) for v in candidatos.values()) if not sin_opcion else 0
    mejor: ResultadoSeleccion | None = None
    if combos and combos <= max_combinaciones:
        mats = [ln.material for ln in lineas]
        for elec in itertools.product(*[candidatos[m] for m in mats]):
            r = _evaluar(dict(zip(mats, elec)), lineas, idx_of, provs_d, hoy, dias_aprobacion)
            costo_cmp = r.costo_total + penalizacion_riesgo * sum(
                (1 - provs_d[p].cumplimiento) * 100 for p in r.detalle_por_proveedor)
            if mejor is None or costo_cmp < mejor._cmp:  # type: ignore[attr-defined]
                r._cmp = costo_cmp  # type: ignore[attr-defined]
                mejor = r

    # Referencia: la opción "más barata por precio unitario", ignorando plazos (para explicar la decisión)
    ref_asig = {}
    for ln in lineas:
        ofs = [o for o in ofertas if o.material == ln.material and o.cumple_especificacion and o.capacidad >= ln.cantidad]
        if ofs:
            ref_asig[ln.material] = min(ofs, key=lambda o: o.precio_unitario).proveedor_id
    referencia = None
    if len(ref_asig) == len(lineas):
        rr = _evaluar(ref_asig, lineas, idx_of, provs_d, hoy, dias_aprobacion)
        referencia = {"asignacion": rr.asignacion, "costo_total": rr.costo_total,
                      "fecha_llegada": rr.fecha_llegada.isoformat() if rr.fecha_llegada else None,
                      "cumple_plazo": bool(rr.fecha_llegada and rr.fecha_llegada <= fecha_requerida)}

    if mejor is None:
        return {"factible": False, "sin_opcion": sin_opcion, "descartes": descartes, "referencia_menor_precio": referencia,
                "motivo": "Ningún proveedor cumple plazo, especificación y capacidad para: " + ", ".join(sin_opcion)}
    return {
        "factible": True,
        "asignacion": mejor.asignacion,
        "costo_total": round(mejor.costo_total),
        "fecha_llegada": mejor.fecha_llegada.isoformat() if mejor.fecha_llegada else None,
        "detalle_por_proveedor": {p: {**d, "llegada": d["llegada"].isoformat(), "neto": round(d["neto"]),
                                      "flete": round(d["flete"]), "total": round(d["total"])}
                                  for p, d in mejor.detalle_por_proveedor.items()},
        "descartes": descartes,
        "referencia_menor_precio": referencia,
    }


# ---------------------------------------------------------------------------------------------
# Cotizaciones (B.5.9)
# ---------------------------------------------------------------------------------------------
def verificar_totales(neto: float, iva: float, flete_monto: float, total: float, tolerancia: float = 1.0) -> dict:
    iva_esperado = round(neto * IVA)
    total_esperado = neto + iva_esperado + flete_monto
    return {"iva_esperado": iva_esperado, "total_esperado": total_esperado,
            "iva_ok": abs(iva - iva_esperado) <= tolerancia, "total_ok": abs(total - total_esperado) <= tolerancia}


def evaluar_cotizacion(lineas_cot: list[dict], solicitadas: dict[str, float], plazo_dias: int, flete_monto: float,
                       hoy: date, fecha_requerida: date, vigencia: date, dias_aprobacion: int = 1) -> dict:
    neto = sum(l["precio"] * l["cantidad"] for l in lineas_cot)
    cotizadas = {l["material"]: l["cantidad"] for l in lineas_cot}
    faltantes = [m for m in solicitadas if m not in cotizadas]
    diferencias = [{"material": m, "solicitado": q, "cotizado": cotizadas[m]}
                   for m, q in solicitadas.items() if m in cotizadas and abs(cotizadas[m] - q) > 1e-9]
    llegada = fecha_llegada_estimada(hoy, dias_aprobacion, plazo_dias)
    return {
        "neto": round(neto), "iva": round(neto * IVA), "flete": round(flete_monto),
        "total_puesto_en_obra": round(neto * (1 + IVA) + flete_monto),
        "neto_mas_flete": round(neto + flete_monto),
        "fecha_llegada": llegada.isoformat(), "cumple_plazo": llegada <= fecha_requerida,
        "holgura": holgura_dias(fecha_requerida, llegada),
        "vencida": vigencia < hoy, "incompleta": bool(faltantes), "faltantes": faltantes,
        "diferencias": diferencias,
    }


# ---------------------------------------------------------------------------------------------
# Plata parada (cámaras y arriendos)
# ---------------------------------------------------------------------------------------------
def dias_sin_movimiento(serie: list[tuple[date, float]], hoy: date, umbral: float) -> dict:
    """serie = [(fecha, fracción de la zona que cambió respecto de la foto anterior)], ordenada o no.
    Devuelve desde cuándo no se mueve y si la historia alcanza (si nunca se movió, son 'al menos' esos días)."""
    if not serie:
        return {"dias": 0, "desde": None, "al_menos": True}
    serie = sorted(serie)
    movimientos = [f for f, c in serie if c >= umbral]
    if movimientos:
        desde = max(movimientos)
        return {"dias": (hoy - desde).days, "desde": desde, "al_menos": False}
    primera = serie[0][0]
    return {"dias": (hoy - primera).days, "desde": primera, "al_menos": True}


def costo_ocioso(dias: int, tarifa_diaria: float, cantidad: float) -> float:
    """Arriendo pagado sin uso: días × tarifa diaria × cantidad (nunca negativo)."""
    return max(0, dias) * tarifa_diaria * cantidad


# Precios de lista de la API de Claude, en US$ por millón de tokens (entrada, salida), para prompts ≤ 100k tokens.
# Los tokens de razonamiento se cobran como salida. Modelo desconocido → no se inventa un precio (None).
# US$ por millón de tokens (entrada, salida). Nova Lite: precio bajo demanda de Bedrock (referencial; confirmar en la consola).
PRECIOS_IA_USD_MTOK = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50),
                       "amazon.nova-lite-v1:0": (0.06, 0.24), "us.amazon.nova-lite-v1:0": (0.06, 0.24),
                       # Bedrock bajo demanda, perfiles globales (referencial; confirmar en la consola de AWS)
                       "global.anthropic.claude-sonnet-4-6": (3.0, 15.0),
                       "global.anthropic.claude-haiku-4-5-20251001-v1:0": (1.0, 5.0),
                       "us.amazon.nova-pro-v1:0": (0.80, 3.20),
                       # Nova 2 Lite, lista oficial de precios de AWS (us-east-2, 19/12/2026)
                       "us.amazon.nova-2-lite-v1:0": (0.33, 2.75),
                       "qwen.qwen3-vl-235b-a22b": (0.53, 2.66), "google.gemma-3-27b-it": (0.23, 0.38)}


def costo_ia_usd(modelo: str, tokens_entrada: int, tokens_salida: int) -> float | None:
    precio = PRECIOS_IA_USD_MTOK.get(modelo)
    if precio is None:
        return None
    return (max(0, tokens_entrada) * precio[0] + max(0, tokens_salida) * precio[1]) / 1_000_000


def repartir_fotos(fotos_por_zona: dict[str, int], max_por_zona: int, max_total: int) -> dict[str, int]:
    """Cuántas fotos se envían a la IA por zona, en el orden del recorrido, sin pasar el tope por zona
    ni el tope del recorrido completo. Las zonas que quedan en 0 no se analizan."""
    cupos, restante = {}, max(0, max_total)
    for zona, n in fotos_por_zona.items():
        cupos[zona] = min(max(0, n), max(0, max_por_zona), restante)
        restante -= cupos[zona]
    return cupos
