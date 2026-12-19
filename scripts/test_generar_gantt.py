"""Tests del cálculo de fechas de la carta Gantt. Correr: python -m unittest scripts/test_generar_gantt.py"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generar_gantt as g  # noqa: E402


class FechasHabiles(unittest.TestCase):
    def test_semana_completa(self):
        self.assertEqual(g.sumar_habiles(dt.date(2027, 1, 4), 5), dt.date(2027, 1, 8))

    def test_salta_fin_de_semana(self):
        self.assertEqual(g.sumar_habiles(dt.date(2027, 1, 7), 3), dt.date(2027, 1, 11))

    def test_salta_feriado(self):  # 26/03/2027 Viernes Santo
        self.assertEqual(g.sumar_habiles(dt.date(2027, 3, 25), 2), dt.date(2027, 3, 29))

    def test_inicio_en_feriado_corre_al_siguiente_habil(self):
        self.assertEqual(g.siguiente_habil(dt.date(2027, 1, 1)), dt.date(2027, 1, 4))


class Secuencia(unittest.TestCase):
    def test_predecesoras_terminan_antes(self):
        tareas = {t["item"]: t for t in g.calcular(g.INICIO_PROVISIONAL)}
        for t in tareas.values():
            for p in t["predecesoras"]:
                self.assertLess(tareas[p]["fin"], t["inicio"], (p, t["item"]))

    def test_cabe_en_seis_meses(self):
        fin = max(t["fin"] for t in g.calcular(g.INICIO_PROVISIONAL))
        self.assertLessEqual(fin, dt.date(2027, 7, 4))


if __name__ == "__main__":
    unittest.main()
