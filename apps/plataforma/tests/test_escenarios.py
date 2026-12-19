"""Escenarios obligatorios de la demo (A–F), el ciclo del agente con IA (simulado) y la auditoría."""
import json

import pytest

from faena import agente as AG
from faena import monitor, semilla
from faena.db import DB
from faena.eventos import verificar_cadena
from faena.herramientas import resolver_decision, stock_fisico


@pytest.fixture()
def db(tmp_path):
    d = DB(tmp_path / "faena_test.db")
    semilla.cargar(d)
    AG._agentes.clear()
    return d


def chat(db, usuario, texto, sesion="t"):
    return AG.procesar_mensaje(db, usuario, texto, sesion)


TEXTO_A = "Necesito pa'l viernes 50 sacos de cemento, 30 planchas OSB 11 y 10 kilos de clavos de 3 pulgadas pa los moldajes del lote 2"


def test_semilla_consistente(db):
    assert db.uno("SELECT COUNT(*) n FROM materiales")["n"] == 108
    assert db.uno("SELECT COUNT(*) n FROM proveedores")["n"] == 12
    assert db.uno("SELECT COUNT(*) n FROM partidas")["n"] == 14
    # todo material tiene al menos un proveedor con precio (si no, el agente no podría cotizarlo)
    assert not db.q("SELECT codigo FROM materiales WHERE codigo NOT IN (SELECT material FROM prov_mat)")
    assert db.uno("SELECT COUNT(*) n FROM solicitudes")["n"] == 20
    assert db.uno("SELECT COUNT(*) n FROM cotizaciones")["n"] == 10
    assert db.uno("SELECT COUNT(*) n FROM ordenes_compra")["n"] == 5
    # cada material está en al menos una partida; las partidas sin suministro están justificadas
    assert not db.q("SELECT codigo FROM materiales WHERE codigo NOT IN (SELECT material FROM matriz)")
    assert not db.q("SELECT codigo FROM partidas WHERE requiere_suministro=0 AND (justificacion_sin_suministro IS NULL OR justificacion_sin_suministro='')")


def test_escenario_A_stock_parcial(db):
    r = chat(db, "Juan Pérez", TEXTO_A)
    lineas = {l["material"]: l for l in db.q("SELECT * FROM solicitud_lineas WHERE solicitud_id='SOL-0021'")}
    assert lineas["MAT-001"]["cantidad_reservada"] == 20 and lineas["MAT-001"]["cantidad_comprar"] == 30
    assert lineas["MAT-010"]["cantidad_reservada"] == 12 and lineas["MAT-010"]["cantidad_comprar"] == 18
    assert lineas["MAT-015"]["cantidad_comprar"] == 10
    oc = db.uno("SELECT * FROM ordenes_compra WHERE solicitud_id='SOL-0021'")
    assert oc and oc["autorizacion"].startswith("politica#")          # bajo el umbral → por política
    herramientas = [p.get("herramienta") for p in r["pasos"]]
    assert herramientas.index("detect_duplicate_requests") < herramientas.index("create_material_request") < herramientas.index("optimize_supplier_selection")


def test_escenario_B_duplicado(db):
    chat(db, "Juan Pérez", TEXTO_A)
    n_oc = db.uno("SELECT COUNT(*) n FROM ordenes_compra")["n"]
    r = chat(db, "Luis Rojas", "Mándenme 40 sacos de cemento pa los moldajes del lote 2 pa'l viernes", "t2")
    assert "ya está pedido" in r["respuesta"]
    assert db.uno("SELECT COUNT(*) n FROM ordenes_compra")["n"] == n_oc            # no se compró de nuevo


def test_escenario_B_adicional_legitimo(db):
    chat(db, "Juan Pérez", TEXTO_A)
    chat(db, "Luis Rojas", "70 sacos de cemento pa los moldajes del lote 2 pa'l viernes", "t2")
    l = db.uno("SELECT * FROM solicitud_lineas WHERE solicitud_id='SOL-0022' AND material='MAT-001'")
    assert l["clasificacion"] == "ADICIONAL_LEGITIMO" and l["cantidad"] == 20


def test_escenario_C_cotizaciones(db):
    r = chat(db, "Carla Muñoz", "Compara las cotizaciones de la SOL-0018")
    assert "Recomiendo Aceros del Centro SpA" in r["respuesta"]
    assert "llega tarde" in r["respuesta"]
    dec = db.uno("SELECT * FROM autorizaciones WHERE tipo='emitir_oc' AND estado='pendiente'")
    assert dec and json.loads(dec["payload"])["proveedor_id"] == "PRV-03"          # supera el umbral → decisión humana


def test_escenario_D_proveedor_posterga(db):
    monitor.ejecutar_monitor(db)
    monitor.proveedor_posterga(db, "OC-0004")
    monitor.ejecutar_monitor(db)
    al = db.uno("SELECT * FROM alertas WHERE tipo='entrega_atrasada_vs_requerida'")
    assert al and al["severidad"] == "Crítica" and "Alternativa" in al["detalle"]
    dec = db.uno("SELECT * FROM autorizaciones WHERE tipo='cambiar_proveedor' AND estado='pendiente'")
    assert dec
    r = resolver_decision(db, dec["id"], "aprobar", "María González")
    assert db.uno("SELECT estado FROM ordenes_compra WHERE id='OC-0004'")["estado"] == "anulada"
    assert db.uno("SELECT * FROM ordenes_compra WHERE id=?", (r["oc_nueva"],))["proveedor_id"] != "PRV-09"


def test_escenario_E_retiro_otra_partida(db):
    antes = stock_fisico(db, "MAT-001")
    r = chat(db, "Pedro Soto", "Saqué 20 sacos de cemento pa la tabiquería del bloque A")
    assert "Bloqueé" in r["respuesta"]
    assert stock_fisico(db, "MAT-001") == antes                                     # no salió sin autorización
    dec = db.uno("SELECT * FROM autorizaciones WHERE tipo='reasignar_material' AND estado='pendiente'")
    resolver_decision(db, dec["id"], "aprobar", "Juan Pérez")
    assert stock_fisico(db, "MAT-001") == antes - 20


def test_retiro_valido_se_registra(db):
    r = chat(db, "Pedro Soto", "Saqué 10 sacos de cemento pa la albañilería del bloque A")
    assert "Registré la salida" in r["respuesta"]


def test_pregunta_si_falta_fecha(db):
    r = chat(db, "Juan Pérez", "necesito 20 planchas de terciado", "s9")
    assert "¿para qué día" in r["respuesta"]
    r2 = chat(db, "Juan Pérez", "pa mañana", "s9")
    assert "Registré SOL-" in r2["respuesta"]


def _video_prueba(ruta, zonas):
    from faena.recorrido.generar_video_demo import generar
    generar(ruta, zonas)


def test_escenario_F_recorrido(db, tmp_path):
    from faena import recorrido_svc
    recorrido_svc.CARPETA = tmp_path / "recorridos"
    video = tmp_path / "rec.mp4"
    _video_prueba(video, ["BODEGA", "BLOQUE-B-LOSA"])
    r = recorrido_svc.analizar_video(db, video, "REC-TEST")
    tipos = [a["tipo"] for a in r["alertas"]]
    assert r["zonas"] == ["BODEGA", "BLOQUE-B-LOSA"]
    # alzaprimas y betonera de la losa B + placa compactadora de fundaciones (P-01 terminó el 20/11)
    assert tipos.count("equipo_arrendado_ocioso") == 3 and "diferencia_stock" in tipos
    assert "equipo_arrendado_no_encontrado" not in tipos          # el generador sí está (la cámara también lo ve)
    assert r["plata_detenida"] == 9 * 350 * 120 + 9 * 12000 + 24 * 9000
    assert db.uno("SELECT estado FROM arriendos WHERE id='ARR-012'")["estado"] == "retiro_solicitado"   # actuó por política


def test_agente_ia_ciclo_tool_calling(db, monkeypatch):
    """Verifica el ciclo percibir → herramienta → evaluar → responder con respuestas simuladas del LLM."""
    guion = [
        {"content": [{"type": "text", "text": "Reviso stock de cemento."},
                     {"type": "tool_use", "id": "t1", "name": "check_available_stock",
                      "input": {"material_codigo": "MAT-001", "fecha_requerida": "2026-12-18"}}]},
        {"content": [{"type": "text", "text": "Hay 20 sacos libres en bodega."}]},
    ]
    llamadas = []

    def falso(self, sistema, mensajes):
        llamadas.append(mensajes[-1])
        return guion[len(llamadas) - 1]

    monkeypatch.setattr(AG.AgenteIA, "_llamar", falso)
    r = AG.AgenteIA(db).procesar("Juan Pérez", "¿cuánto cemento hay?", "ia1")
    assert r["respuesta"] == "Hay 20 sacos libres en bodega."
    assert r["pasos"][1]["herramienta"] == "check_available_stock"
    resultado = json.loads(llamadas[1]["content"][0]["content"])
    assert resultado["libre_en_bodega"] == 20                                     # el dato vino de la herramienta


def test_registro_encadenado_detecta_alteraciones(db):
    chat(db, "Juan Pérez", TEXTO_A)
    assert verificar_cadena(db)["integra"]
    db.ejecutar("UPDATE eventos SET justificacion='editado a mano' WHERE id=3")
    v = verificar_cadena(db)
    assert not v["integra"] and v["evento_alterado"] == 3


def test_recorrido_zona_con_error_no_genera_alertas_falsas(db, tmp_path, monkeypatch):
    from faena import recorrido_svc

    class MotorQueFalla:
        nombre = "anthropic:prueba"

        def analizar(self, zona, cuadros):
            raise RuntimeError("sin conexión")

    recorrido_svc.CARPETA = tmp_path / "recorridos"
    monkeypatch.setattr(recorrido_svc, "_motor", lambda: MotorQueFalla())
    video = tmp_path / "rec.mp4"
    _video_prueba(video, ["BODEGA", "BLOQUE-B-LOSA"])
    r = recorrido_svc.analizar_video(db, video, "REC-ERR")
    assert r["alertas"] == [] and set(r["zonas_con_error"]) == {"BODEGA", "BLOQUE-B-LOSA"}


def test_recorrido_sin_objetos_avisa_faltantes(db, tmp_path, monkeypatch):
    from faena import recorrido_svc

    class MotorVacio:
        nombre = "anthropic:prueba"

        def analizar(self, zona, cuadros):
            return {"zona": zona, "objetos": []}

    recorrido_svc.CARPETA = tmp_path / "recorridos"
    monkeypatch.setattr(recorrido_svc, "_motor", lambda: MotorVacio())
    video = tmp_path / "rec.mp4"
    _video_prueba(video, ["BODEGA", "BLOQUE-B-LOSA"])
    tipos = [a["tipo"] for a in recorrido_svc.analizar_video(db, video, "REC-VACIO")["alertas"]]
    assert tipos.count("equipo_arrendado_no_encontrado") == 4 and "diferencia_stock" in tipos


# ----------------------------------------------------------------------------- catálogo ampliado (presupuesto de la obra)
def test_medidas_se_normalizan_sin_tocar_fracciones_ni_fechas():
    from faena.herramientas import norm, norm_medidas
    assert norm_medidas(norm("perfil 100 x 100 x 3 mm")) == "perfil 100x100x3 mm"
    assert norm_medidas(norm("cuadrado 100/100/3")) == "cuadrado 100x100x3"
    assert norm_medidas(norm("pino 2 por 4")) == "pino 2x4"
    assert norm_medidas(norm("perno 3/4")) == "perno 3/4"
    assert norm_medidas(norm("pa el 18/12/2026")) == "pa el 18/12/2026"


def test_fraccion_no_se_lee_como_fecha():
    from datetime import date
    from faena.parser_demo import interpretar_fecha
    assert interpretar_fecha("200 pernos de 3/4 pa el jueves", date(2026, 12, 14)) == date(2026, 12, 17)


def test_pedido_perfil_cuadrado(db):
    r = chat(db, "Juan Pérez", "necesito 10 perfiles cuadrados de 100x100x3 mm pal viernes pa la estructura del bloque C")
    linea = db.uno("SELECT * FROM solicitud_lineas WHERE solicitud_id='SOL-0021'")
    assert linea["material"] == "MAT-049" and linea["partida"] == "P-11"
    assert linea["cantidad_reservada"] == 2 and linea["cantidad_comprar"] == 8
    assert "OC-" in r["respuesta"]


def test_material_fuera_de_presupuesto_no_se_inventa(db):
    n_sol = db.uno("SELECT COUNT(*) n FROM solicitudes")["n"]
    r = chat(db, "Juan Pérez", "necesito 4 bombas de agua sumergibles pal viernes pa la estructura")
    assert "no encuentro" in r["respuesta"].lower() and "presupuesto" in r["respuesta"]
    assert db.uno("SELECT COUNT(*) n FROM solicitudes")["n"] == n_sol              # no registra nada inventado
    assert db.uno("SELECT COUNT(*) n FROM alertas WHERE tipo='material_fuera_presupuesto'")["n"] == 1
