"""Plata parada: cámara de bodega (movimiento por diferencia de imágenes), cálculo y acciones dentro de la política."""
from datetime import date

import numpy as np
import pytest

from faena import agente as AG
from faena import camaras as CAM
from faena import dominio as D
from faena import plata_parada as PP
from faena import semilla
from faena.db import DB
from faena.monitor import avanzar_reloj


@pytest.fixture()
def db(tmp_path):
    d = DB(tmp_path / "faena_test.db")
    semilla.cargar(d)
    AG._agentes.clear()
    return d


def test_dias_sin_movimiento():
    hoy = date(2026, 12, 14)
    serie = [(date(2026, 12, 1), 0.2), (date(2026, 12, 4), 0.15), (date(2026, 12, 8), 0.01)]
    assert D.dias_sin_movimiento(serie, hoy, 0.06) == {"dias": 10, "desde": date(2026, 12, 4), "al_menos": False}
    nunca = D.dias_sin_movimiento([(date(2026, 12, 2), 0.0), (date(2026, 12, 3), 0.01)], hoy, 0.06)
    assert nunca["dias"] == 12 and nunca["al_menos"]
    assert D.costo_ocioso(9, 350, 120) == 378_000 and D.costo_ocioso(-2, 1000, 1) == 0


def test_cambio_en_zona_ignora_la_luz_y_detecta_movimiento():
    rng = np.random.default_rng(1)
    base = rng.integers(0, 255, (200, 300, 3), dtype=np.uint8)
    mas_luz = np.clip(base.astype(int) * 1.1 + 8, 0, 255).astype(np.uint8)
    movido = base.copy()
    movido[20:120, 20:120] = 0
    assert CAM.cambio_en_zona(base, mas_luz, (0, 0, 0.5, 1)) < CAM.UMBRAL_CAMBIO
    assert CAM.cambio_en_zona(base, movido, (0, 0, 0.5, 1)) > CAM.UMBRAL_CAMBIO
    assert CAM.cambio_en_zona(base, movido, (0.6, 0, 0.4, 1)) == 0      # el cambio está fuera de esa zona


def test_camara_demo_mide_dias_sin_movimiento(db):
    est = {p["referencia"]: p for p in CAM.estado_camara(db, "CAM-BODEGA")["puntos"]}
    assert est["MAT-001"]["dias_sin_movimiento"] == 0                     # el cemento se usa a diario
    assert est["ARR-019"]["dias_sin_movimiento"] == 10                    # generador quieto desde el 04/12
    assert est["MAT-008"]["dias_sin_movimiento"] == 11                    # malla sobrante de la losa B
    assert est["ARR-024"]["dias_sin_movimiento"] >= 24


def test_calculo_de_plata_parada(db):
    r = PP.calcular(db)
    arr = {i["id"]: i for i in r["arriendos"]}
    assert arr["ARR-024"]["monto"] == 24 * 9000 and arr["ARR-024"]["dentro_politica"]          # partida terminada + cámara
    assert arr["ARR-012"]["monto"] == 9 * 350 * 120 and arr["ARR-012"]["accion"] == "confirmar_y_retirar"   # solo documentos
    assert arr["ARR-019"]["accion"] == "decision_devolver"                                     # partida aún abierta
    assert "ARR-021" not in arr                                                                # andamio en uso
    assert r["gasto_arriendos"] == sum(i["monto"] for i in r["arriendos"])
    mat = {i["id"]: i for i in r["materiales"]}
    assert mat["MAT-008"]["monto"] == 12 * 21000 and mat["MAT-008"]["accion"] == "usar_antes_de_comprar"
    assert mat["MAT-022"]["accion"] == "frenar_compra"
    assert "MAT-001" not in mat


def test_pregunta_plata_parada_actua_segun_politica(db):
    r = AG.procesar_mensaje(db, "María González", "¿Cuánta plata tenemos parada en la obra?")
    herramientas = [p.get("herramienta") for p in r["pasos"]]
    assert herramientas[1:3] == ["check_site_cameras", "find_idle_money"]
    assert "Hoy hay $" in r["respuesta"] and "dentro de la política" in r["respuesta"]
    assert db.uno("SELECT estado FROM arriendos WHERE id='ARR-024'")["estado"] == "retiro_solicitado"
    assert db.uno("SELECT estado FROM arriendos WHERE id='ARR-019'")["estado"] == "activo"     # no se devuelve solo
    pend = db.q("SELECT aprobador_rol FROM autorizaciones WHERE tipo='retiro_arriendo' AND estado='pendiente'")
    assert len(pend) == 3
    # preguntar de nuevo no duplica decisiones ni avisos
    AG.procesar_mensaje(db, "María González", "¿qué tenemos parado?")
    assert len(db.q("SELECT 1 FROM autorizaciones WHERE tipo='retiro_arriendo' AND estado='pendiente'")) == 3
    assert db.uno("SELECT COUNT(*) n FROM alertas WHERE tipo='material_parado'")["n"] == 2


def test_al_pasar_el_dia_la_camara_saca_foto_y_el_monitor_actua(db):
    antes = PP.calcular(db)["gasto_arriendos"]
    r = avanzar_reloj(db, 1)
    assert db.uno("SELECT COUNT(*) n FROM camara_fotos WHERE fecha='2026-12-15'")["n"] == 1
    assert any(x.get("resultado") == "retiro_solicitado_por_politica" for x in r["plata_parada"])
    despues = PP.calcular(db)
    assert all(i["id"] != "ARR-024" for i in despues["arriendos"])        # ya se pidió su retiro
    assert despues["gasto_arriendos"] > antes - 24 * 9000                 # el resto siguió sumando un día
