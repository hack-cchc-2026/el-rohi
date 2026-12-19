"""Modo operación: fecha real, obra sin movimientos de ejemplo, revisión diaria automática."""
import pytest

from faena import db as DBmod
from faena import plata_parada as PP
from faena import semilla
from faena.db import DB
from faena.monitor import ejecutar_monitor


@pytest.fixture()
def op(tmp_path):
    d = DB(tmp_path / "faena.db")
    semilla.cargar(d, entorno="operacion")
    return d


def test_operacion_usa_fecha_real_y_parte_sin_movimientos(op):
    assert op.hoy() == DBmod.hoy_chile()
    for tabla in ("solicitudes", "ordenes_compra", "cotizaciones", "alertas", "autorizaciones", "eventos", "conversacion", "reservas"):
        assert op.uno(f"SELECT COUNT(*) n FROM {tabla}")["n"] == 0, tabla
    # lo que la obra ya tiene: presupuesto, proveedores, inventario y arriendos vigentes
    assert op.uno("SELECT COUNT(*) n FROM materiales")["n"] == 108
    assert op.uno("SELECT COUNT(*) n FROM proveedores")["n"] == 12
    assert op.uno("SELECT COUNT(*) n FROM arriendos WHERE estado='activo'")["n"] == 5
    assert op.uno("SELECT COUNT(*) n FROM camara_fotos")["n"] > 0


def test_revision_diaria_una_vez_por_dia(op):
    ejecutar_monitor(op)
    hechos = op.uno("SELECT COUNT(*) n FROM eventos WHERE herramienta IN ('request_rental_return','flag_idle_material')")["n"]
    assert hechos > 0
    assert op.uno("SELECT estado FROM arriendos WHERE id='ARR-024'")["estado"] == "retiro_solicitado"   # por política
    ejecutar_monitor(op)                                                                                 # mismo día: no repite
    assert op.uno("SELECT COUNT(*) n FROM eventos WHERE herramienta IN ('request_rental_return','flag_idle_material')")["n"] == hechos
    assert op.uno("SELECT COUNT(*) n FROM camara_fotos WHERE fecha=?", (op.hoy().isoformat(),))["n"] == 1
    assert all(i["id"] != "ARR-024" for i in PP.calcular(op)["arriendos"])


def test_demo_sigue_con_su_guion(tmp_path):
    d = DB(tmp_path / "demo.db")
    semilla.cargar(d)
    assert d.hoy().isoformat() == "2026-12-14" and d.uno("SELECT COUNT(*) n FROM solicitudes")["n"] == 20
