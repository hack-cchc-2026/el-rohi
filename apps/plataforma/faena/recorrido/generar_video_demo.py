#!/usr/bin/env python3
"""
Genera un video SINTÉTICO de recorrido para la demo (escenario F), sin tener que grabar en la obra.
Cada zona empieza con su cartel QR real (el mismo de docs/carteles_zonas_QR.pdf) y sigue con una escena
dibujada que recorre la cámara. Es un video de ejemplo: en modo demo la visión usa respuestas de ejemplo;
con IA real hay que grabar un recorrido de verdad.

Uso:
  python faena/recorrido/generar_video_demo.py --salida datos/demo/recorrido_demo.mp4
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np

try:
    from .generar_qr_zonas import cartel
except ImportError:  # ejecutado como script
    from generar_qr_zonas import cartel

W, H, FPS = 960, 540, 20
ZONAS_DEMO = ["BODEGA", "BLOQUE-B-LOSA"]


def _texto(img, t, xy, escala=0.8, color=(255, 255, 255)):
    cv2.putText(img, t, xy, cv2.FONT_HERSHEY_SIMPLEX, escala, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, t, xy, cv2.FONT_HERSHEY_SIMPLEX, escala, color, 2, cv2.LINE_AA)


def _escena(zona: str, rng: np.random.Generator) -> np.ndarray:
    """Panorama ancho (2× el cuadro) que la cámara recorre de izquierda a derecha."""
    ancho = W * 2
    ruido = rng.integers(0, 40, (H // 6, ancho // 6, 1)).astype(np.uint8)
    base = cv2.resize(ruido, (ancho, H), interpolation=cv2.INTER_NEAREST)[:, :, None]
    img = np.empty((H, ancho, 3), np.uint8)
    img[:] = (150, 160, 165)                      # muro / cielo gris
    img[H * 2 // 3:] = (95, 110, 120)             # piso de hormigón
    img = cv2.add(img, np.repeat(base, 3, axis=2))
    if zona == "BODEGA":
        for k in range(6):                         # pallets de sacos de cemento
            x0 = 120 + k * 280
            for fila in range(4):
                for c in range(3):
                    x, y = x0 + c * 70, 330 - fila * 40
                    cv2.rectangle(img, (x, y), (x + 64, y + 36), (200, 205, 210), -1)
                    cv2.rectangle(img, (x, y), (x + 64, y + 36), (90, 90, 90), 2)
            _texto(img, "sacos de cemento", (x0, 400), 0.6)
        for k in range(12):                        # planchas OSB apoyadas
            x = 1500 + k * 30
            cv2.rectangle(img, (x, 120), (x + 24, 380), (70, 150, 200), -1)
            cv2.rectangle(img, (x, 120), (x + 24, 380), (40, 90, 130), 2)
        _texto(img, "planchas OSB", (1500, 410), 0.6)
    else:
        for k in range(40):                        # atados de alzaprimas
            x = 80 + k * 26
            cv2.line(img, (x, 90), (x + 10, 380), (40, 70, 160), 7)
        _texto(img, "alzaprimas", (300, 420), 0.7)
        cv2.circle(img, (1450, 260), 90, (40, 140, 230), -1)   # betonera
        cv2.circle(img, (1450, 260), 90, (20, 60, 110), 4)
        cv2.rectangle(img, (1360, 340), (1540, 380), (60, 60, 60), -1)
        _texto(img, "betonera", (1390, 420), 0.7)
        for c in range(4):                         # pallet de cemento a la intemperie
            cv2.rectangle(img, (1700 + c * 50, 330), (1745 + c * 50, 370), (200, 205, 210), -1)
    return img


def generar(salida: Path, zonas: list[str] | None = None, segundos_por_zona: int = 6) -> Path:
    salida = Path(salida)
    salida.parent.mkdir(parents=True, exist_ok=True)
    vw = cv2.VideoWriter(str(salida), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    rng = np.random.default_rng(1)
    for z in zonas or ZONAS_DEMO:
        c = cv2.cvtColor(np.array(cartel(z)), cv2.COLOR_RGB2BGR)
        c = cv2.resize(c, (int(c.shape[1] * H / c.shape[0]), H))
        f = np.full((H, W, 3), 200, np.uint8)
        x0 = (W - c.shape[1]) // 2
        f[:, x0:x0 + c.shape[1]] = c
        for _ in range(FPS):                       # 1 segundo apuntando al cartel
            vw.write(f)
        pan = _escena(z, rng)
        n = FPS * segundos_por_zona
        for t in range(n):                         # la cámara camina por la zona
            x = int((pan.shape[1] - W) * t / max(1, n - 1))
            cuadro = pan[:, x:x + W].copy()
            _texto(cuadro, f"Recorrido de ejemplo - {z}", (20, 40), 0.8, (0, 200, 255))
            vw.write(cuadro)
    vw.release()
    return salida


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--salida", type=Path, default=Path("datos/demo/recorrido_demo.mp4"))
    ap.add_argument("zonas", nargs="*")
    a = ap.parse_args()
    print(f"Video generado: {generar(a.salida, a.zonas or None)}")
