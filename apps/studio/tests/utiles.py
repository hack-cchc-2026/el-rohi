import io

import cv2
import numpy as np
from PIL import Image


def png(ancho=200, alto=100, color=(120, 80, 40), ruido=0) -> bytes:
    arr = np.full((alto, ancho, 3), color, np.uint8)
    if ruido:
        arr = np.clip(arr + np.random.default_rng(ruido).integers(-40, 40, arr.shape), 0, 255).astype(np.uint8)
    b = io.BytesIO()
    Image.fromarray(arr).save(b, "PNG")
    return b.getvalue()


def video(ruta, segundos=5, fps=10, tam=(160, 120)):
    w = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), fps, tam)
    for k in range(segundos * fps):
        w.write(np.full((tam[1], tam[0], 3), (k * 5) % 255, np.uint8))
    w.release()


def subir(cliente, datos=None, nombre="a.png", **meta):
    r = cliente.post("/api/v1/images/import", files=[("archivos", (nombre, datos or png(), "image/png"))],
                     data={"usuario": "ana", **meta})
    assert r.status_code == 200, r.text
    return r.json()
