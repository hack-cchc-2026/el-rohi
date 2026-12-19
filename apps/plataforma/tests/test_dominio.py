"""Tests de las fórmulas determinísticas (el LLM nunca calcula esto)."""
from datetime import date

from faena import dominio as D


def test_formatos():
    assert D.clp(1234567.4) == "$1.234.567"
    assert D.fecha_cl("2026-12-18") == "18/12/2026"
    assert D.cant(1, "saco") == "1 saco" and D.cant(20, "saco") == "20 sacos"


def test_rut():
    assert D.rut_dv(76111222) == D.rut_dv(76111222)
    assert D.rut_valido("11.111.111-1")
    assert not D.rut_valido("11.111.111-2")


def test_dias_habiles_y_feriados():
    lunes = date(2026, 12, 14)
    assert D.sumar_dias_habiles(lunes, 4) == date(2026, 12, 18)       # viernes
    assert D.sumar_dias_habiles(date(2026, 12, 24), 1) == date(2026, 12, 28)  # salta el 25 (feriado) y el fin de semana
    assert D.dias_habiles_entre(date(2026, 12, 16), date(2026, 12, 18)) == 2
    assert D.dias_habiles_entre(date(2026, 12, 22), date(2026, 12, 17)) == -3


def test_disponible_neto_no_cuenta_cotizaciones_ni_oc_sin_confirmar():
    r = D.disponible_neto(80, 60, [(30, date(2026, 12, 15)), (10, None), (5, date(2026, 12, 30))], date(2026, 12, 18))
    assert r["libre_en_bodega"] == 20
    assert r["oc_en_plazo"] == 30 and r["oc_sin_confirmar"] == 10 and r["oc_tardias"] == 5
    assert r["disponible_neto"] == 50


def test_cantidad_a_comprar():
    assert D.cantidad_a_comprar(50, 20) == 30
    assert D.cantidad_a_comprar(10, 25) == 0


def test_clasificacion_duplicados():
    assert D.clasificar_duplicado(40, 50, True, 0, True)["clasificacion"] == "DUPLICADO"
    r = D.clasificar_duplicado(70, 50, True, 2, True)
    assert r["clasificacion"] == "ADICIONAL_LEGITIMO" and r["cantidad_a_procesar"] == 20
    assert D.clasificar_duplicado(40, 50, True, 15, True)["clasificacion"] == "NUEVA"   # fuera de la ventana
    assert D.clasificar_duplicado(40, 50, False, 0, True)["clasificacion"] == "NUEVA"   # otra partida


def test_riesgo():
    assert D.clasificar_riesgo(-1) == "Crítico"
    assert D.clasificar_riesgo(0) == "Alto" and D.clasificar_riesgo(2) == "Alto"
    assert D.clasificar_riesgo(4) == "Medio" and D.clasificar_riesgo(6) == "Bajo"


def test_flete_y_despacho_gratis():
    assert D.flete(400_000, 10, 15_000, 900, 300_000) == 0
    assert D.flete(100_000, 10, 15_000, 900, 300_000) == 24_000


def test_iva_y_totales():
    v = D.verificar_totales(100_000, 19_000, 5_000, 124_000)
    assert v["iva_ok"] and v["total_ok"]
    assert not D.verificar_totales(100_000, 18_000, 0, 118_000)["iva_ok"]


def test_optimizacion_prefiere_quien_cumple_plazo_aunque_otro_sea_mas_barato():
    hoy, req = date(2026, 12, 14), date(2026, 12, 17)
    lineas = [D.Linea("FE10", 100)]
    ofertas = [D.Oferta("BARATO", "FE10", 5000, 6, 1000), D.Oferta("RAPIDO", "FE10", 6000, 1, 1000)]
    provs = [D.DatosProveedor("BARATO", "Barato", 80, 0, 0, None, 0.8), D.DatosProveedor("RAPIDO", "Rápido", 5, 0, 0, None, 0.95)]
    r = D.optimizar_seleccion(lineas, ofertas, provs, req, hoy, 0)
    assert r["factible"] and r["asignacion"] == {"FE10": "RAPIDO"}
    assert r["referencia_menor_precio"]["asignacion"] == {"FE10": "BARATO"}
    assert r["referencia_menor_precio"]["cumple_plazo"] is False


def test_optimizacion_considera_flete_en_el_costo_total():
    hoy, req = date(2026, 12, 14), date(2026, 12, 18)
    lineas = [D.Linea("A", 10)]
    ofertas = [D.Oferta("LEJOS", "A", 1000, 1, 100), D.Oferta("CERCA", "A", 1100, 1, 100)]
    provs = [D.DatosProveedor("LEJOS", "Lejos", 100, 20_000, 500, None, 0.9), D.DatosProveedor("CERCA", "Cerca", 2, 0, 0, None, 0.9)]
    r = D.optimizar_seleccion(lineas, ofertas, provs, req, hoy, 0)
    assert r["asignacion"] == {"A": "CERCA"}   # 11.000 < 10.000 + 70.000 de flete


def test_optimizacion_sin_opcion():
    r = D.optimizar_seleccion([D.Linea("A", 10)], [D.Oferta("P", "A", 1, 10, 100)],
                              [D.DatosProveedor("P", "P", 1, 0, 0, None, 1)], date(2026, 12, 15), date(2026, 12, 14))
    assert not r["factible"] and r["sin_opcion"] == ["A"]


def test_control_matriz():
    assert D.control_matriz(140, 20, 150, 0.05)["excede"]
    assert not D.control_matriz(100, 50, 150, 0.05)["excede"]
