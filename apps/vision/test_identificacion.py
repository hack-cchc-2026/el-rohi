"""Vocabulario, fusión de cajas, decisión de tres opiniones, árbitro y unidades. Sin llamar a Bedrock."""
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

import identificacion as ID


class Falso:
    def __init__(self, texto, entrada=1000, salida=20):
        self.texto, self.uso, self.pedidos = texto, {"inputTokens": entrada, "outputTokens": salida}, []

    def converse(self, **kw):
        self.pedidos.append(kw)
        return {"output": {"message": {"content": [{"text": self.texto}]}}, "usage": self.uso, "stopReason": "end_turn"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.gasto, self.cliente, self.tope = ID.GASTO, ID._cliente, ID.TOPE_MES_USD
        ID.GASTO = Path(self.tmp.name) / "gasto.jsonl"
        self.im = Image.new("RGB", (200, 100), "gray")

    def tearDown(self):
        ID.GASTO, ID._cliente, ID.TOPE_MES_USD = self.gasto, self.cliente, self.tope
        self.tmp.cleanup()


class Vocabulario(unittest.TestCase):
    def test_frases_en_ingles_y_mapeo_al_catalogo(self):
        clases = ID.clases_dino()
        self.assertIn(("Fierro", "bundle of steel rebar", ""), clases)
        self.assertEqual(ID.CODIGO["Ladrillos"], "ALB-LAD")
        self.assertTrue(all(n in ID.NOMBRES for n, _, _ in clases))
        self.assertNotIn("Inodoro", ID.NOMBRES)          # nada de baño u oficina en el vocabulario de obra

    def test_fusion_entre_clases_es_una_sola_pila(self):
        dets = [dict(clase="Tubería PVC", puntaje=.41, caja=[84, 116, 514, 262]),
                dict(clase="Fierro", puntaje=.45, caja=[86, 115, 515, 262]),
                dict(clase="Ladrillos", puntaje=.50, caja=[604, 8, 738, 144])]
        out = ID.fusionar(dets)
        self.assertEqual([d["clase"] for d in out], ["Ladrillos", "Fierro"])
        self.assertEqual(out[1]["alternativas"], {"Fierro": .45, "Tubería PVC": .41})

    def test_fusion_descarta_bajo_el_umbral_de_su_clase(self):
        self.assertEqual(ID.fusionar([dict(clase="Pallet", puntaje=.30, caja=[0, 0, 50, 50])]), [])


class Decision(unittest.TestCase):
    def test_tres_opiniones(self):
        self.assertEqual(ID.decidir("Fierro", .40, "Fierro", None), ("Fierro", "confirmado"))
        self.assertEqual(ID.decidir("Fierro", .38, "Malla", "Fierro"), ("Fierro", "confirmado_arbitro"))
        self.assertEqual(ID.decidir("Malla", .36, "Fierro", "Fierro"), ("Fierro", "confirmado_arbitro"))
        self.assertEqual(ID.decidir("Malla", .36, "Fierro", None), ("Malla", "revisar"))
        self.assertEqual(ID.decidir("Malla", .36, "Fierro", "Tablas"), ("Malla", "revisar"))
        self.assertEqual(ID.decidir("Fierro", .20, "Fierro", None), ("Fierro", "revisar"))   # bajo su umbral


class Arbitro(Base):
    def test_lista_cerrada_registra_costo(self):
        ID._cliente = Falso('{"material": "fierro", "confianza": "alta"}')
        clase, conf, usd = ID.arbitrar(self.im, [10, 10, 100, 90], "job")
        self.assertEqual((clase, conf), ("Fierro", "alta"))
        self.assertAlmostEqual(usd, (1000 * .80 + 20 * 3.20) / 1e6)
        texto = ID._cliente.pedidos[0]["messages"][0]["content"][1]["text"]
        self.assertIn("no_se", texto)
        self.assertAlmostEqual(ID.gasto_mes(), usd)

    def test_no_sabe_o_fuera_de_lista_es_none(self):
        for r in ('{"material": "no_se"}', '{"material": "Inodoro"}', 'texto sin json'):
            ID._cliente = Falso(r)
            self.assertIsNone(ID.arbitrar(self.im, [0, 0, 50, 50])[0])

    def test_tope_detiene_las_llamadas(self):
        ID._cliente = Falso('{"material": "Fierro"}', entrada=10_000_000)
        ID.TOPE_MES_USD = 1
        ID.arbitrar(self.im, [0, 0, 50, 50])
        self.assertTrue(ID.tope_alcanzado())
        self.assertEqual(ID.arbitrar(self.im, [0, 0, 50, 50]), (None, None, 0.0))
        self.assertEqual(len(ID._cliente.pedidos), 1)


class Unidades(Base):
    def test_estimado_con_rango(self):
        ID._cliente = Falso('{"estimado": 30, "minimo": 25, "maximo": 35, "como": "ladrillos visibles"}')
        u, _ = ID.estimar_unidades(self.im, [0, 0, 50, 50], "Ladrillos")
        self.assertEqual((u["estimado"], u["minimo"], u["maximo"], u["tipo"]), (30, 25, 35, "estimado_ia"))

    def test_sin_evidencia_no_inventa(self):
        for r in ('{"estimado": null}', '{"estimado": -3}', '{"estimado": "muchos"}', '{}'):
            ID._cliente = Falso(r)
            self.assertIsNone(ID.estimar_unidades(self.im, [0, 0, 50, 50], "Fierro")[0])

    def test_rango_incoherente_se_corrige(self):
        ID._cliente = Falso('{"estimado": 10, "minimo": 20, "maximo": 5}')
        u, _ = ID.estimar_unidades(self.im, [0, 0, 50, 50], "Tablas")
        self.assertEqual((u["minimo"], u["maximo"]), (10, 10))


class YOLO(unittest.TestCase):
    def test_solo_clases_utiles_en_obra(self):
        import motor
        self.assertNotIn("Maleta", motor.YOLO_UTILES)
        self.assertIn("Persona", motor.YOLO_UTILES)


if __name__ == "__main__":
    unittest.main()
