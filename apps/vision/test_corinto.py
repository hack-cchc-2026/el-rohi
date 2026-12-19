import unittest
import corinto


class Corinto(unittest.TestCase):
    def test_catalogo(self):
        self.assertEqual(len(corinto.catalogo()),41)
        self.assertNotIn('IMG-00016',[x[0] for x in corinto.referencias()])

    def test_semana_y_oc(self):
        job = dict(frames=[])
        self.assertFalse(corinto.plan(job,'2026-12-19')['filas'])
        r = corinto.plan(job,'2027-03-28',True)
        self.assertEqual((r['inicio'],r['fin']),('2027-03-22','2027-03-28'))
        cemento = next(x for x in r['filas'] if x['material'].startswith('M-045'))
        self.assertEqual((cemento['estado'],cemento['esperado'],cemento['cantidad']),
                         ('No observado','432',None))

    def test_pasadas(self):
        frames = [dict(items=[dict(clase='Ladrillos',acuerdo=True,piezas=n)]) for n in (2,3,2)]
        r = corinto.plan(dict(frames=frames),'2027-03-22')
        ladrillo = next(x for x in r['filas'] if x['material'].startswith('M-047'))
        self.assertEqual((ladrillo['frame'],ladrillo['cantidad'],ladrillo['esperado']),(1,3,'7488'))

    def test_tablas_sin_medidas(self):
        dia = next(x['inicio'] for x in corinto.leer('gantt') if x['item']=='1.2')
        r = corinto.plan(dict(frames=[dict(items=[dict(clase='Tablas',acuerdo=True,piezas=20)])]),dia)
        pino = [x for x in r['filas'] if 'PINO' in x['material']]
        self.assertEqual(len(pino),2)
        self.assertTrue(all(x['cantidad'] is None for x in pino))
