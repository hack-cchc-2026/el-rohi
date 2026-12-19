#!/usr/bin/env python3
"""
Genera carteles QR imprimibles (uno por zona) para pegar en la obra.
Cada cartel tiene el QR "FAENA:ZONA:<NOMBRE>" y el nombre de la zona en grande.

Uso:
  python generar_qr_zonas.py BODEGA BLOQUE-A-P1 BLOQUE-B-LOSA ACOPIO-ARIDOS --salida carteles/
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PREFIJO_QR = "FAENA:ZONA:"


def fuente(tam: int):
    for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/Library/Fonts/Arial Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        if Path(ruta).exists():
            return ImageFont.truetype(ruta, tam)
    return ImageFont.load_default()


def cartel(zona: str, ancho: int = 1240, alto: int = 1754) -> Image.Image:
    """Cartel tamaño A4 a 150 ppp."""
    qr = cv2.QRCodeEncoder.create().encode(PREFIJO_QR + zona)
    lado = 1000
    qr = cv2.resize(qr, (lado, lado), interpolation=cv2.INTER_NEAREST)
    img = Image.new("RGB", (ancho, alto), "white")
    img.paste(Image.fromarray(qr).convert("RGB"), ((ancho - lado) // 2, 200))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, ancho, 130], fill=(15, 37, 71))  # azul marino
    d.text((ancho // 2, 65), "FAENA AI · ZONA", font=fuente(60), fill="white", anchor="mm")
    d.text((ancho // 2, 1340), zona, font=fuente(110), fill=(15, 37, 71), anchor="mm")
    d.rectangle([0, alto - 60, ancho, alto], fill=(255, 122, 0))  # naranja de seguridad
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zonas", nargs="+")
    ap.add_argument("--salida", default="carteles", type=Path)
    a = ap.parse_args()
    a.salida.mkdir(parents=True, exist_ok=True)
    paginas = []
    for z in a.zonas:
        z = z.strip().upper()
        img = cartel(z)
        img.save(a.salida / f"QR_{z}.png")
        paginas.append(img)
    paginas[0].save(a.salida / "carteles_zonas.pdf", save_all=True, append_images=paginas[1:], resolution=150)
    print(f"{len(paginas)} carteles en {a.salida}/ (PNG + carteles_zonas.pdf para imprimir)")


if __name__ == "__main__":
    main()
