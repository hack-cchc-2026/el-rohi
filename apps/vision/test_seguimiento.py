import unittest
from seguimiento import track

def item(x,name='Tubería',model='YOLO'):
    return dict(clase=name,caja=[x,0,x+50,40],puntaje=.8,modelo=model)

class Temporal(unittest.TestCase):
    def test_simultaneos(self):
        a=[dict(items=[item(x),item(x+80)]) for x in [0,10,15]]
        track(a)
        self.assertEqual([[t['track'] for t in f['items']] for f in a],[[1,2]]*3)
    def test_doble_detector(self):
        a=[dict(items=[item(0),item(1,model='DINO')])]
        track(a)
        self.assertEqual(len(a[0]['items']),1)
        self.assertEqual(a[0]['items'][0]['modelo'],'YOLO + DINO')
    def test_cambio_clase(self):
        a=[dict(items=[item(0)]),dict(items=[item(1,'Sacos')])]
        track(a)
        self.assertNotEqual(a[0]['items'][0]['track'],a[1]['items'][0]['track'])
