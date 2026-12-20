"""Acceso desde el celular por la wifi (página /camara del recorrido diario).

Apagado por defecto: la plataforma escucha solo en 127.0.0.1. Con ROHI_PLATAFORMA_LAN=1 escucha en todas las
interfaces y todo pedido que no venga de este equipo necesita el código de acceso: se abre una vez la URL con
?codigo=XXXX (el QR de /inventario) y queda guardado en una cookie del teléfono. Sin túneles públicos.
"""
from __future__ import annotations

import io
import ipaddress
import secrets
import socket
from urllib.parse import parse_qsl, urlencode

from . import config

COOKIE = "rohi_acceso"
DURACION_COOKIE = 30 * 24 * 3600          # 30 días: el teléfono de la obra no pide el código cada mañana
LOCALES = {"127.0.0.1", "::1", "localhost"}


def ip_lan() -> str | None:
    """IP privada de este equipo en la wifi, o None si no hay red local. No envía paquetes (UDP sin datos)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))           # dirección de documentación: solo elige la interfaz de salida
            ip = s.getsockname()[0]
    except OSError:
        return None
    try:
        dir_ip = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip if dir_ip.is_private and not dir_ip.is_loopback else None


def url_camara() -> str | None:
    ip = ip_lan()
    return f"http://{ip}:{config.PORT}/camara?codigo={config.CODIGO_ACCESO}" if ip else None


def qr_svg(texto: str) -> str:
    """Código QR como SVG, generado aquí mismo (sin servicios externos)."""
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


def codigo_valido(valor: str | None) -> bool:
    return bool(valor) and secrets.compare_digest(str(valor).encode(), config.CODIGO_ACCESO.encode())


# Cabeceras que pone un proxy o túnel (Cloudflare, ngrok, nginx): el pedido viene de afuera aunque entre por 127.0.0.1.
CABECERAS_PROXY = {b"x-forwarded-for", b"forwarded", b"x-real-ip", b"cf-connecting-ip", b"cf-ray", b"x-forwarded-host"}


def es_local(scope) -> bool:
    cliente = scope.get("client")
    if not (bool(cliente) and cliente[0] in LOCALES):
        return False
    for k, v in scope.get("headers", []):
        k = k.lower()
        if k in CABECERAS_PROXY:
            return False
        if k == b"host" and v.decode("latin-1").split(":")[0].lower() not in LOCALES:
            return False
    return True


def _por_https(scope) -> bool:
    if scope.get("scheme") == "https":
        return True
    return any(k.lower() == b"x-forwarded-proto" and v.strip().lower() == b"https" for k, v in scope.get("headers", []))


PAGINA_SIN_CODIGO = """<!doctype html><html lang="es-CL"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ROHI · Falta el código</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;background:#12263a;color:#fff;margin:0;padding:32px 22px;
line-height:1.45}b{color:#f26b1d}div{max-width:460px;margin:auto}</style></head><body><div>
<h1>Falta el código de acceso</h1>
<p>Para abrir ROHI desde el teléfono, escanea con la cámara del celular el <b>código QR</b> que aparece en el computador,
en la página Inventario por video, recuadro «Abrir en el celular».</p>
<p>El teléfono tiene que estar en la misma wifi que el computador.</p></div></body></html>"""


class AccesoMovil:
    """Middleware ASGI. Con LAN apagado no hace nada. Con LAN encendido: el computador (127.0.0.1) pasa directo;
    el resto necesita la cookie con el código, o ?codigo=XXXX en la URL (que fija la cookie y se quita de la URL)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not config.PLATAFORMA_LAN or es_local(scope):
            return await self.app(scope, receive, send)
        query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
        if codigo_valido(query.get("codigo")):
            resto = urlencode({k: v for k, v in query.items() if k != "codigo"})
            destino = scope.get("path", "/") + (f"?{resto}" if resto else "")
            cookie = f"{COOKIE}={config.CODIGO_ACCESO}; Path=/; Max-Age={DURACION_COOKIE}; HttpOnly; SameSite=Lax" + ("; Secure" if _por_https(scope) else "")
            return await _responder(send, 303, b"", [(b"location", destino.encode()), (b"set-cookie", cookie.encode())])
        if codigo_valido(_cookie(scope, COOKIE)):
            return await self.app(scope, receive, send)
        if scope.get("path", "").startswith("/api/"):
            return await _responder(send, 401, '{"error": "Falta el código de acceso (escanea el QR en el computador)"}'.encode(),
                                    [(b"content-type", b"application/json; charset=utf-8")])
        return await _responder(send, 401, PAGINA_SIN_CODIGO.encode(), [(b"content-type", b"text/html; charset=utf-8")])


def _cookie(scope, nombre: str) -> str | None:
    for k, v in scope.get("headers", []):
        if k == b"cookie":
            for parte in v.decode("latin-1").split(";"):
                clave, _, valor = parte.strip().partition("=")
                if clave == nombre:
                    return valor
    return None


async def _responder(send, status: int, cuerpo: bytes, headers: list) -> None:
    await send({"type": "http.response.start", "status": status,
                "headers": headers + [(b"content-length", str(len(cuerpo)).encode()), (b"cache-control", b"no-store")]})
    await send({"type": "http.response.body", "body": cuerpo})
