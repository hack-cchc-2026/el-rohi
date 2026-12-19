import unittest
from unittest.mock import patch
from contraste import cantidad, contrastar


def dato(n):
    return dict(fin='end_turn',texto='{"tablas":%s}' % n)


class TestContraste(unittest.TestCase):
    def test_invalido(self):
        for n in ('false','-1','null','4.5','"7"'):
            self.assertIsNone(cantidad(dato(n),'tablas'))
        self.assertIsNone(cantidad(dict(dato(5),fin='max_tokens'),'tablas'))

    @patch('contraste.prueba',return_value=dato(10))
    def test_ahorro(self,api):
        self.assertEqual(contrastar(None,None,'tablas',None,10)['propuesta'],10)
        self.assertEqual(api.call_count,1)

    @patch('contraste.prueba',side_effect=[dato(10),dato(8)])
    def test_discrepancia(self,api):
        self.assertIsNone(contrastar(None,None,'tablas',None)['propuesta'])

    @patch('contraste.prueba',return_value=dato(10))
    def test_dos_modelos_no_anulan_evidencia_local(self,api):
        self.assertIsNone(contrastar(None,None,'tablas',None,20)['propuesta'])
