import unittest
from pathlib import Path
import cv2
import numpy as np
from conteo import zona,auditar

class Zonas(unittest.TestCase):
    def test_vacio(self):
        self.assertIsNone(zona(np.zeros((120,160),np.uint8),[0,0,160,120]))

    @unittest.skipUnless(Path("muestras/obra-01.jpeg").is_file(), "falta la foto de muestra (no va en el repositorio)")
    def test_traslado(self):
        img=cv2.imread("muestras/obra-01.jpeg",0)
        box=[1,137,318,352]
        z=zona(img,box)
        self.assertTrue(z[0]>150 and z[1]>180 and z[2]>300)
        offset=np.array([30,25,30,25])
        self.assertEqual(zona(np.pad(img,((25,0),(30,0))),box+offset),list(z+offset))

    def test_inclinacion(self):
        items=[dict(p=[[0,i],[24,i],[24,i+4],[0,i+4]]) for i in range(0,50,10)]
        items.append(dict(p=[[0,50],[24,65],[24,70],[0,55]]))
        self.assertEqual(len(auditar(items,25,72)),5)
