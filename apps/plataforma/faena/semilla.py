"""
Datos de demostración COMPLETAMENTE SINTÉTICOS: obra ficticia "Condominio Los Robles", Talca, Región del Maule.
Proveedores, RUT, personas y precios son inventados (es_simulado = 1). No hay información empresarial real.
Las inconsistencias se introducen solo donde los escenarios de demo las necesitan.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date

from .db import DB
from .dominio import rut_dv

HOY_INICIAL = date(2026, 12, 14)  # lunes

POLITICA = {
    "umbral_oc_automatica_clp": 1_000_000,      # OC bajo este neto se emiten por política (nivel 2)
    "dias_aprobacion": 1,                       # días hábiles que toma una aprobación humana
    "dias_aprobacion_politica": 0,              # por política no se espera aprobación
    "dias_gracia_arriendo": 2,
    "dias_equipo_sin_uso": 3,                   # equipo arrendado quieto en cámara (partida aún abierta) → decisión
    "dias_material_sin_movimiento": 7,          # material quieto en cámara → aviso de plata parada
    "ventana_duplicados_dias": 7,
    "tolerancia_recorrido": 0.30,
    "proveedores_habilitados": "todos_los_del_maestro",
    "firmada_por": "María González (Administradora de obra)",
    "firmada_el": "2026-12-01",
}

OBRA = {"id": "OBRA-001", "nombre": "Condominio Los Robles (obra ficticia)", "region": "Maule", "comuna": "Talca",
        "direccion": "Av. Lircay 2500, Talca (dirección ficticia)", "lat": -35.4100, "lon": -71.6300}

USUARIOS = [
    ("U1", "Juan Pérez", "jefe_terreno", "+56 9 1111 1111", "P-02"),
    ("U2", "Pedro Soto", "bodeguero", "+56 9 2222 2222", None),
    ("U3", "María González", "administradora_obra", "+56 9 3333 3333", None),
    ("U4", "Luis Rojas", "profesional_terreno", "+56 9 4444 4444", "P-07"),
    ("U5", "Carla Muñoz", "adquisiciones", "+56 9 5555 5555", None),
]

PARTIDAS = [
    ("P-01", "Fundaciones bloque A", "m3", 1, None, "terminada", "2026-11-20", "BLOQUE-A", ["fundaciones", "fundacion"]),
    ("P-02", "Moldajes lote 2 (muros bloque C)", "m2", 1, None, "en_ejecucion", None, "BLOQUE-C",
     ["moldaje", "moldajes", "lote 2", "lote dos", "muros bloque c"]),
    ("P-03", "Hormigón muros bloque C", "m3", 1, None, "en_ejecucion", None, "BLOQUE-C", ["hormigon muros", "hormigonado muros", "muros c"]),
    ("P-04", "Losa bloque B", "m2", 1, None, "terminada", "2026-12-05", "BLOQUE-B-LOSA", ["losa bloque b", "losa b"]),
    ("P-05", "Enfierradura losa bloque C", "kg", 1, None, "en_ejecucion", None, "BLOQUE-C", ["enfierradura", "losa bloque c", "losa c"]),
    ("P-06", "Albañilería bloque A", "m2", 1, None, "en_ejecucion", None, "BLOQUE-A", ["albañileria", "albanileria", "ladrillo", "muro de ladrillo"]),
    ("P-07", "Tabiquería bloque A", "m2", 1, None, "en_ejecucion", None, "BLOQUE-A", ["tabiqueria", "tabique", "tabiques"]),
    ("P-08", "Instalaciones sanitarias", "gl", 1, None, "en_ejecucion", None, "BLOQUE-A", ["sanitario", "sanitarias", "alcantarillado", "agua potable"]),
    ("P-09", "Techumbre bloque A", "m2", 1, None, "por_iniciar", None, "BLOQUE-A", ["techumbre", "techo", "cubierta"]),
    ("P-10", "Aseo y retiro de escombros", "gl", 0, "Servicio subcontratado a suma alzada; no consume materiales de bodega.",
     "en_ejecucion", None, "GENERAL", ["aseo", "escombros"]),
]

# codigo, nombre, especificación, unidad, categoría, sinónimos, precio referencia, controlar en recorrido
MATERIALES = [
    ("MAT-001", "Cemento corriente saco 25 kg", "Cemento corriente, saco 25 kg", "saco", "cemento",
     ["cemento", "saco de cemento", "sacos de cemento", "cemento corriente", "sacos cemento"], 5200, 1),
    ("MAT-002", "Hormigón premezclado H-30", "H-30 (G25), 90% NC, asentamiento 10 cm", "m3", "hormigon",
     ["hormigon", "hormigón", "premezclado", "h30", "h-30"], 98000, 0),
    ("MAT-003", "Arena gruesa", "Arena gruesa lavada", "m3", "aridos", ["arena", "arena gruesa"], 22000, 0),
    ("MAT-004", "Gravilla", "Gravilla 3/4\"", "m3", "aridos", ["gravilla", "ripio"], 24000, 0),
    ("MAT-005", "Fierro estriado A630 Ø8 mm × 6 m", "A630-420H, Ø8 mm, 6 m", "barra", "fierro",
     ["fierro 8", "fierro del 8", "fe 8", "barra 8", "fierro de 8"], 3900, 1),
    ("MAT-006", "Fierro estriado A630 Ø10 mm × 6 m", "A630-420H, Ø10 mm, 6 m", "barra", "fierro",
     ["fierro 10", "fierro del 10", "fe 10", "fierro de 10"], 6100, 1),
    ("MAT-007", "Fierro estriado A630 Ø12 mm × 6 m", "A630-420H, Ø12 mm, 6 m", "barra", "fierro",
     ["fierro 12", "fierro del 12", "fe 12", "fierro de 12"], 8800, 1),
    ("MAT-008", "Malla Acma C-92", "Malla electrosoldada C-92, 2,6×5 m", "plancha", "fierro", ["malla acma", "acma", "malla c92"], 21000, 0),
    ("MAT-009", "Alambre negro N°18", "Alambre negro recocido N°18", "kg", "fierro", ["alambre", "alambre negro", "amarra"], 1900, 0),
    ("MAT-010", "Plancha OSB 11,1 mm 1,22×2,44 m", "OSB 11,1 mm", "plancha", "madera",
     ["osb", "osb 11", "placa osb", "osb de 11", "planchas osb", "plancha osb", "osb 11 mm"], 13900, 1),
    ("MAT-011", "Plancha OSB 15 mm 1,22×2,44 m", "OSB 15 mm", "plancha", "madera", ["osb 15", "osb de 15"], 18900, 0),
    ("MAT-012", "Terciado moldaje 18 mm", "Terciado fenólico 18 mm", "plancha", "madera", ["terciado", "terciado 18", "fenolico"], 32000, 0),
    ("MAT-013", "Pino dimensionado 2×4\" × 3,2 m", "Pino radiata seco 2×4\"", "unidad", "madera",
     ["pino 2x4", "2x4", "pino dimensionado", "pino de 2x4"], 3400, 0),
    ("MAT-014", "Pino dimensionado 2×2\" × 3,2 m", "Pino radiata seco 2×2\"", "unidad", "madera", ["2x2", "pino 2x2"], 1900, 0),
    ("MAT-015", "Clavo corriente 3\"", "Clavo corriente 3\"", "kg", "fijaciones",
     ["clavo 3", "clavos de 3", "clavos de tres pulgadas", "clavo corriente 3", "clavos 3", "clavos de 3 pulgadas"], 2300, 0),
    ("MAT-016", "Clavo corriente 4\"", "Clavo corriente 4\"", "kg", "fijaciones", ["clavo 4", "clavos de 4", "clavos de cuatro pulgadas"], 2300, 0),
    ("MAT-017", "Tornillo autoperforante 8×3/4\" (caja 100)", "Autoperforante punta broca", "caja", "fijaciones",
     ["autoperforante", "tornillo metalcon", "tornillos autoperforantes"], 4900, 0),
    ("MAT-018", "Perfil Metalcon montante 60CA085 × 3 m", "Montante 60CA085", "unidad", "metalcon",
     ["montante", "montantes", "metalcon montante", "60ca"], 4300, 0),
    ("MAT-019", "Perfil Metalcon canal 61C085 × 3 m", "Canal 61C085", "unidad", "metalcon", ["canal", "canales", "metalcon canal", "61c"], 3700, 0),
    ("MAT-020", "Plancha yeso-cartón ST 15 mm", "Yeso-cartón estándar 15 mm", "plancha", "metalcon",
     ["volcanita", "yeso carton", "yeso-carton", "volcanita 15", "planchas de volcanita"], 9800, 0),
    ("MAT-021", "Plancha yeso-cartón RH 12,5 mm", "Yeso-cartón resistente a humedad", "plancha", "metalcon",
     ["volcanita rh", "yeso carton rh", "volcanita verde"], 11200, 0),
    ("MAT-022", "Lana mineral 50 mm", "Lana mineral rollo 50 mm", "rollo", "aislacion", ["lana mineral", "aislante", "lana"], 24900, 0),
    ("MAT-023", "Ladrillo fiscal", "Ladrillo fiscal hecho a máquina", "unidad", "albanileria", ["ladrillo", "ladrillos", "ladrillo fiscal"], 290, 0),
    ("MAT-024", "Mortero de pega saco 25 kg", "Mortero predosificado", "saco", "cemento", ["mortero", "mortero de pega"], 3900, 0),
    ("MAT-025", "Tubo PVC sanitario 110 mm × 6 m", "PVC sanitario 110 mm", "unidad", "sanitario", ["pvc 110", "tubo 110", "pvc sanitario"], 15900, 0),
    ("MAT-026", "Tubo PVC hidráulico 20 mm × 6 m", "PVC hidráulico 20 mm", "unidad", "sanitario", ["pvc 20", "tubo 20"], 3900, 0),
    ("MAT-027", "Polietileno 0,2 mm rollo 100 m²", "Polietileno negro 0,2 mm", "rollo", "varios", ["polietileno", "nylon", "plastico"], 29900, 0),
    ("MAT-028", "Desmoldante 20 L", "Desmoldante base aceite", "bidon", "varios", ["desmoldante", "aceite moldaje"], 34900, 0),
    ("MAT-029", "Teja asfáltica", "Teja asfáltica", "m2", "techumbre", ["teja asfaltica", "teja", "tejas"], 8900, 0),
    ("MAT-030", "Fieltro asfáltico 15 lb", "Fieltro 15 lb, rollo", "rollo", "techumbre", ["fieltro"], 19900, 0),
]

MATRIZ = {
    "P-01": [("MAT-001", 400), ("MAT-003", 30), ("MAT-004", 40), ("MAT-005", 300), ("MAT-009", 120)],
    "P-02": [("MAT-001", 150), ("MAT-010", 120), ("MAT-012", 60), ("MAT-013", 300), ("MAT-015", 60), ("MAT-028", 6)],
    "P-03": [("MAT-002", 180), ("MAT-001", 100), ("MAT-027", 20)],
    "P-04": [("MAT-002", 95), ("MAT-008", 140), ("MAT-006", 400), ("MAT-009", 150)],
    "P-05": [("MAT-006", 600), ("MAT-007", 450), ("MAT-008", 160), ("MAT-009", 200), ("MAT-005", 200)],
    "P-06": [("MAT-023", 18000), ("MAT-024", 300), ("MAT-001", 120)],
    "P-07": [("MAT-018", 600), ("MAT-019", 250), ("MAT-020", 420), ("MAT-021", 120), ("MAT-017", 40), ("MAT-022", 90), ("MAT-014", 100)],
    "P-08": [("MAT-025", 80), ("MAT-026", 160)],
    "P-09": [("MAT-029", 520), ("MAT-030", 25), ("MAT-011", 180), ("MAT-013", 200), ("MAT-016", 40)],
}

# id, razón social, rut cuerpo, comuna, lat, lon, categorías, flete fijo, flete/km, despacho gratis desde, plazo, cumplimiento, factor precio
PROVEEDORES = [
    ("PRV-01", "Ferretería Lircay Ltda.", 76111222, "Talca", -35.4250, -71.6600,
     ["cemento", "fijaciones", "madera", "metalcon", "sanitario", "aislacion", "varios"], 15000, 900, 300000, 1, 0.92, 1.05),
    ("PRV-02", "Distribuidora Maule Construye SpA", 76222333, "Maule", -35.5200, -71.7000,
     ["cemento", "aridos", "fierro", "madera", "albanileria"], 20000, 1000, 800000, 2, 0.88, 0.95),
    ("PRV-03", "Aceros del Centro SpA", 76333444, "Talca", -35.4400, -71.6900, ["fierro", "fijaciones"],
     25000, 1200, 1500000, 2, 0.95, 0.98),
    ("PRV-04", "Maderas San Javier Ltda.", 76444555, "San Javier", -35.5950, -71.7300, ["madera"], 18000, 900, 600000, 2, 0.85, 0.96),
    ("PRV-05", "Comercial Curicó Materiales SpA", 76555666, "Curicó", -34.9830, -71.2400,
     ["cemento", "fierro", "madera", "metalcon", "techumbre", "sanitario"], 35000, 1100, 2000000, 3, 0.90, 0.93),
    ("PRV-06", "Áridos Río Claro Ltda.", 76666777, "Río Claro", -35.2830, -71.2660, ["aridos"], 30000, 1500, 900000, 2, 0.87, 0.97),
    ("PRV-07", "Hormigones del Maule SpA", 76777888, "Talca", -35.4600, -71.6100, ["hormigon"], 0, 0, 0, 1, 0.94, 1.00),
    ("PRV-08", "Ferretería Linares Centro Ltda.", 76888999, "Linares", -35.8460, -71.5930,
     ["cemento", "fijaciones", "madera", "metalcon", "sanitario", "aislacion", "albanileria"], 28000, 1000, 1200000, 2, 0.80, 1.00),
    ("PRV-09", "Metalcon Sur Distribución SpA", 76999000, "Talca", -35.4180, -71.6450, ["metalcon", "aislacion", "fijaciones"],
     15000, 800, 500000, 1, 0.93, 0.98),
    ("PRV-10", "Mayorista Constitución Ltda.", 77100200, "Constitución", -35.3330, -72.4170,
     ["cemento", "fierro", "madera", "techumbre", "varios"], 45000, 1300, 2500000, 4, 0.78, 0.88),
]

# Stock físico inicial (ingresos) por material
STOCK_INICIAL = {
    "MAT-001": 80, "MAT-003": 6, "MAT-004": 8, "MAT-005": 40, "MAT-006": 50, "MAT-007": 30, "MAT-008": 12, "MAT-009": 60,
    "MAT-010": 12, "MAT-011": 0, "MAT-012": 18, "MAT-013": 90, "MAT-014": 40, "MAT-015": 0, "MAT-016": 15, "MAT-017": 10,
    "MAT-018": 40, "MAT-019": 20, "MAT-020": 60, "MAT-021": 14, "MAT-022": 8, "MAT-023": 3500, "MAT-024": 45,
    "MAT-025": 12, "MAT-026": 30, "MAT-027": 2, "MAT-028": 2, "MAT-029": 0, "MAT-030": 0,
}

# Reservas existentes (stock comprometido para otras partidas)
RESERVAS = [("MAT-001", "P-06", 40), ("MAT-001", "P-03", 20), ("MAT-020", "P-07", 40), ("MAT-018", "P-07", 30)]

ARRIENDOS = [
    ("ARR-012", "alzaprima / puntal", 120, "BLOQUE-B-LOSA", "P-04", "Arriendos Maule SpA (ficticio)", 350, "2026-10-20"),
    ("ARR-015", "betonera", 1, "BLOQUE-B-LOSA", "P-04", "Equipos del Centro Ltda. (ficticio)", 12000, "2026-10-20"),
    ("ARR-019", "generador", 1, "BODEGA", "P-07", "Equipos del Centro Ltda. (ficticio)", 25000, "2026-11-25"),
    ("ARR-021", "andamio (cuerpos)", 40, "BLOQUE-A", "P-06", "Arriendos Maule SpA (ficticio)", 900, "2026-11-10"),
    ("ARR-024", "placa compactadora", 1, "BODEGA", "P-01", "Equipos del Centro Ltda. (ficticio)", 9000, "2026-10-01"),
]


# Catálogo ampliado desde el presupuesto (ver faena/catalogo_obra.py)
from . import catalogo_obra as _cat  # noqa: E402

PARTIDAS = PARTIDAS + _cat.PARTIDAS_EXTRA
MATERIALES = MATERIALES + _cat.MATERIALES_EXTRA
for _p, _items in _cat.MATRIZ_EXTRA.items():
    MATRIZ[_p] = MATRIZ.get(_p, []) + _items
STOCK_INICIAL = {**STOCK_INICIAL, **_cat.STOCK_EXTRA}
PROVEEDORES = [(*p[:6], p[6] + _cat.CATEGORIAS_EXTRA.get(p[0], []), *p[7:]) for p in PROVEEDORES] + _cat.PROVEEDORES_EXTRA


def _variacion(prov: str, mat: str) -> float:
    h = int(hashlib.md5(f"{prov}{mat}".encode()).hexdigest()[:4], 16)
    return 0.97 + (h % 700) / 10000  # entre 0,97 y 1,04


def cargar(db: DB, reset: bool = True, entorno: str = "demo") -> None:
    """demo: guion del pitch (fecha simulada 14/12/2026, historial de solicitudes, OC y cotizaciones).
    operacion: misma obra (presupuesto, proveedores, inventario, arriendos vigentes) SIN movimientos y con fecha real."""
    operacion = entorno == "operacion"
    if reset and db.ruta.exists():
        db.ruta.unlink()
    db.inicializar()
    db.set_config("entorno", entorno)
    db.set_config("reloj", "real" if operacion else "simulado")
    db.set_config("hoy_simulado", HOY_INICIAL.isoformat())
    db.set_config("politica", POLITICA)
    db.set_config("obra", OBRA)

    with db.tx() as c:
        c.execute("INSERT INTO obra VALUES (:id,:nombre,:region,:comuna,:direccion,:lat,:lon,1)", OBRA)
        c.executemany("INSERT INTO usuarios VALUES (?,?,?,?,?)", USUARIOS)
        c.executemany("INSERT INTO partidas VALUES (?,?,?,?,?,?,?,?,?)",
                      [(*p[:8], json.dumps(p[8], ensure_ascii=False)) for p in PARTIDAS])
        c.executemany("INSERT INTO materiales VALUES (?,?,?,?,?,?,?,?)",
                      [(m[0], m[1], m[2], m[3], m[4], json.dumps(m[5], ensure_ascii=False), m[6], m[7]) for m in MATERIALES])
        for partida, items in MATRIZ.items():
            c.executemany("INSERT INTO matriz VALUES (?,?,?,?)", [(mat, partida, q, 0.05) for mat, q in items])

        cat_por_mat = {m[0]: m[4] for m in MATERIALES}
        precio_ref = {m[0]: m[6] for m in MATERIALES}
        for p in PROVEEDORES:
            pid, rs, cuerpo, comuna, lat, lon, cats, ff, fk, gratis, plazo, cumpl, factor = p
            rut = f"{cuerpo:,}".replace(",", ".") + "-" + rut_dv(cuerpo)
            c.execute("INSERT INTO proveedores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
                      (pid, rs, rut, comuna, lat, lon, json.dumps(cats), f"Vendedor {comuna} (ficticio)",
                       f"ventas@{pid.lower()}.example", "+56 71 200 0000", ff, fk, gratis or None, plazo, cumpl))
            for mat, cat in cat_por_mat.items():
                if cat in cats:
                    precio = round(precio_ref[mat] * factor * _variacion(pid, mat))
                    c.execute("INSERT INTO prov_mat VALUES (?,?,?,?,?,?)", (pid, mat, precio, plazo, 100000, "2027-01-31"))

        for mat, q in STOCK_INICIAL.items():
            if q:
                c.execute("INSERT INTO movimientos (fecha,tipo,material,cantidad,partida,responsable,referencia) VALUES "
                          "('2026-12-01','ingreso',?,?,NULL,'Pedro Soto','Inventario inicial')", (mat, q))
        for mat, partida, q in ([] if operacion else RESERVAS):
            c.execute("INSERT INTO reservas (material,partida,cantidad,linea_id,estado,fecha) VALUES (?,?,?,NULL,'activa','2026-12-02')",
                      (mat, partida, q))
        c.executemany("INSERT INTO arriendos VALUES (?,?,?,?,?,?,?,?, 'activo')", ARRIENDOS)

        if not operacion:
            _historial(c)

    from . import camaras
    camaras.cargar_demo(db)


def _sol(c, sid, fecha, solicitante, partida, texto, estado, prioridad, lineas):
    c.execute("INSERT INTO solicitudes VALUES (?,?,?,?,?,?,?,1)", (sid, fecha, solicitante, partida, texto, estado, prioridad))
    ids = []
    for mat, q, freq, est, *extra in lineas:
        cur = c.execute("INSERT INTO solicitud_lineas (solicitud_id,material,cantidad,fecha_requerida,partida,estado,"
                        "cantidad_reservada,cantidad_comprar,clasificacion,referencia) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (sid, mat, q, freq, partida, est, 0, q if est in ("en_cotizacion", "en_orden_compra", "por_comprar") else 0,
                         "NUEVA", extra[0] if extra else None))
        ids.append(cur.lastrowid)
    return ids


def _oc(c, oid, prov, sol, fecha, entrega, confirmada, estado, lineas, partida, flete=0):
    neto = sum(q * p for _, q, p, _ in lineas)
    c.execute("INSERT INTO ordenes_compra VALUES (?,?,?,?,?,?,?,?,?,?)",
              (oid, prov, sol, fecha, entrega, confirmada, estado, neto, flete, "Histórico (antes de FAENA)"))
    for mat, q, p, rec in lineas:
        c.execute("INSERT INTO oc_lineas VALUES (?,?,?,?,?,?,NULL)", (oid, mat, q, p, rec, partida))


def _cot(c, cid, sol, prov, fecha, vig, plazo, flete, estado, lineas):
    c.execute("INSERT INTO cotizaciones VALUES (?,?,?,?,?,?,?,?)", (cid, sol, prov, fecha, vig, plazo, flete, estado))
    c.executemany("INSERT INTO cotizacion_lineas VALUES (?,?,?,?)", [(cid, m, q, p) for m, q, p in lineas])


def _historial(c) -> None:
    """20 solicitudes, 10 cotizaciones y 5 OC con estados variados (incluye parciales y duplicados para la demo)."""
    S = _sol
    S(c, "SOL-0001", "2026-11-03", "Juan Pérez", "P-01", "Cemento para fundaciones", "cerrada", "normal", [("MAT-001", 200, "2026-11-06", "consumida")])
    S(c, "SOL-0002", "2026-11-04", "Juan Pérez", "P-01", "Fierro 8 fundaciones", "cerrada", "normal", [("MAT-005", 150, "2026-11-08", "consumida")])
    S(c, "SOL-0003", "2026-11-10", "Luis Rojas", "P-06", "Ladrillos albañilería", "cerrada", "normal", [("MAT-023", 6000, "2026-11-14", "entregada_a_terreno")])
    S(c, "SOL-0004", "2026-11-12", "Luis Rojas", "P-06", "Mortero de pega", "cerrada", "normal", [("MAT-024", 100, "2026-11-15", "entregada_a_terreno")])
    S(c, "SOL-0005", "2026-11-17", "Juan Pérez", "P-04", "Malla acma losa B", "cerrada", "normal", [("MAT-008", 140, "2026-11-21", "consumida")])
    S(c, "SOL-0006", "2026-11-18", "Juan Pérez", "P-04", "Fierro 10 losa B", "cerrada", "normal", [("MAT-006", 380, "2026-11-22", "consumida")])
    S(c, "SOL-0007", "2026-11-24", "Juan Pérez", "P-02", "Terciado moldaje", "cerrada", "normal", [("MAT-012", 40, "2026-11-28", "entregada_a_terreno")])
    S(c, "SOL-0008", "2026-11-25", "Juan Pérez", "P-02", "Pino 2x4 moldajes", "cerrada", "normal", [("MAT-013", 150, "2026-11-29", "entregada_a_terreno")])
    S(c, "SOL-0009", "2026-11-26", "Luis Rojas", "P-07", "Montantes y canales", "recibida_parcial", "normal",
      [("MAT-018", 150, "2026-12-02", "recibida_parcial"), ("MAT-019", 60, "2026-12-02", "recibida_total")])
    S(c, "SOL-0010", "2026-11-27", "Luis Rojas", "P-08", "PVC sanitario", "cerrada", "normal", [("MAT-025", 40, "2026-12-03", "entregada_a_terreno")])
    S(c, "SOL-0011", "2026-12-01", "Juan Pérez", "P-03", "Polietileno curado", "cerrada", "normal", [("MAT-027", 6, "2026-12-04", "consumida")])
    S(c, "SOL-0012", "2026-12-07", "Luis Rojas", "P-07", "Montantes y canales 2ª etapa", "en_orden_compra", "alta",
      [("MAT-018", 200, "2026-12-17", "en_orden_compra"), ("MAT-019", 80, "2026-12-17", "en_orden_compra")])
    S(c, "SOL-0013", "2026-12-07", "Juan Pérez", "P-02", "Desmoldante", "en_orden_compra", "normal", [("MAT-028", 3, "2026-12-15", "en_orden_compra")])
    S(c, "SOL-0014", "2026-12-08", "Luis Rojas", "P-07", "Lana mineral", "en_cotizacion", "normal", [("MAT-022", 40, "2026-12-22", "en_cotizacion")])
    # Duplicados sembrados: dos personas pidieron volcanita para la misma partida
    S(c, "SOL-0015", "2026-12-09", "Luis Rojas", "P-07", "Volcanita 15 tabiques", "por_comprar", "normal", [("MAT-020", 120, "2026-12-21", "por_comprar")])
    S(c, "SOL-0016", "2026-12-10", "Juan Pérez", "P-07", "necesito volcanita pa los tabiques del A", "por_comprar", "normal", [("MAT-020", 100, "2026-12-22", "por_comprar")])
    S(c, "SOL-0017", "2026-12-10", "Luis Rojas", "P-08", "PVC hidráulico", "en_cotizacion", "normal", [("MAT-026", 60, "2026-12-23", "en_cotizacion")])
    S(c, "SOL-0018", "2026-12-10", "Juan Pérez", "P-05", "Fierro 10 y 12 losa bloque C", "en_cotizacion", "alta",
      [("MAT-006", 300, "2026-12-18", "en_cotizacion"), ("MAT-007", 250, "2026-12-18", "en_cotizacion")])
    S(c, "SOL-0019", "2026-12-11", "Luis Rojas", "P-09", "Teja asfáltica techumbre", "en_cotizacion", "normal", [("MAT-029", 260, "2027-01-08", "en_cotizacion")])
    S(c, "SOL-0020", "2026-12-11", "Juan Pérez", "P-01", "Gravilla (anulada por error de partida)", "anulada", "normal", [("MAT-004", 10, "2026-12-15", "anulada")])

    # Órdenes de compra (OC-0002 con recepción parcial; OC-0004 es la del escenario D)
    _oc(c, "OC-0001", "PRV-02", "SOL-0001", "2026-11-03", "2026-11-05", 1, "recibida_total", [("MAT-001", 200, 4950, 200)], "P-01")
    _oc(c, "OC-0002", "PRV-09", "SOL-0009", "2026-11-27", "2026-12-01", 1, "recibida_parcial",
        [("MAT-018", 150, 4210, 110), ("MAT-019", 60, 3620, 60)], "P-07")
    _oc(c, "OC-0003", "PRV-01", "SOL-0013", "2026-12-09", "2026-12-15", 1, "emitida", [("MAT-028", 3, 36600, 0)], "P-02")
    _oc(c, "OC-0004", "PRV-09", "SOL-0012", "2026-12-09", "2026-12-16", 1, "emitida",
        [("MAT-018", 200, 4220, 0), ("MAT-019", 80, 3630, 0)], "P-07")
    _oc(c, "OC-0005", "PRV-07", "SOL-0011", "2026-12-01", "2026-12-03", 1, "recibida_total", [("MAT-002", 30, 98000, 30)], "P-03")
    c.execute("INSERT INTO movimientos (fecha,tipo,material,cantidad,partida,responsable,referencia) VALUES "
              "('2026-12-01','recepcion','MAT-018',110,'P-07','Pedro Soto','OC-0002 guía 55821 (parcial)')")

    # Cotizaciones (COT-008/009/010 son las del escenario C)
    _cot(c, "COT-001", "SOL-0014", "PRV-09", "2026-12-09", "2026-12-19", 1, 0, "recibida", [("MAT-022", 40, 24300)])
    _cot(c, "COT-002", "SOL-0014", "PRV-08", "2026-12-09", "2026-12-12", 2, 38000, "recibida", [("MAT-022", 40, 23900)])
    _cot(c, "COT-003", "SOL-0017", "PRV-01", "2026-12-11", "2026-12-21", 1, 0, "recibida", [("MAT-026", 60, 4100)])
    _cot(c, "COT-004", "SOL-0017", "PRV-08", "2026-12-11", "2026-12-21", 2, 30000, "recibida", [("MAT-026", 50, 3850)])
    _cot(c, "COT-005", "SOL-0019", "PRV-05", "2026-12-11", "2027-01-05", 3, 60000, "recibida", [("MAT-029", 260, 8300)])
    _cot(c, "COT-006", "SOL-0019", "PRV-10", "2026-12-11", "2027-01-05", 4, 0, "recibida", [("MAT-029", 260, 7900)])
    _cot(c, "COT-007", "SOL-0013", "PRV-01", "2026-12-08", "2026-12-18", 1, 0, "adjudicada", [("MAT-028", 3, 36600)])
    _cot(c, "COT-008", "SOL-0018", "PRV-10", "2026-12-11", "2026-12-24", 5, 0, "recibida", [("MAT-006", 300, 5400), ("MAT-007", 250, 7800)])
    _cot(c, "COT-009", "SOL-0018", "PRV-03", "2026-12-11", "2026-12-24", 2, 0, "recibida", [("MAT-006", 300, 6000), ("MAT-007", 250, 8600)])
    _cot(c, "COT-010", "SOL-0018", "PRV-05", "2026-12-11", "2026-12-24", 3, 120000, "recibida", [("MAT-006", 300, 5800), ("MAT-007", 250, 8400)])


def exportar_json(db: DB) -> dict:
    """Exporta los maestros como JSON (formato estándar de preimplementación)."""
    return {t: db.q(f"SELECT * FROM {t}") for t in ("obra", "partidas", "materiales", "matriz", "proveedores", "prov_mat")}
