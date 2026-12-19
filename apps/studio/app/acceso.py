"""Acceso desde otro teléfono (por un túnel https): todo pedido que no venga de este Mac necesita el código.

Del Mac = cliente 127.0.0.1, Host local y sin cabeceras de proxy. Un túnel (Cloudflare, ngrok) entra por 127.0.0.1,
pero trae cabeceras de proxy o un Host público: cuenta como de afuera.
Sin FDS_CODIGO_ACCESO, lo de afuera se rechaza siempre (403). Con código: ?codigo=XXXX lo guarda en una cookie HttpOnly
por 30 días y lo quita de la dirección; sin código, 401.
"""
from __future__ import annotations

import os
import secrets
from urllib.parse import parse_qsl, urlencode

LOCALES = {"127.0.0.1", "::1", "localhost"}
CABECERAS_PROXY = {b"x-forwarded-for", b"forwarded", b"x-real-ip", b"cf-connecting-ip", b"cf-ray", b"x-forwarded-host"}
COOKIE = "fds_acceso"
DURACION = 30 * 24 * 3600

PAGINA = """<!doctype html><html lang="es-CL"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>FAENA Dataset Studio · Falta el código</title>
<style>body{font-family:system-ui,-apple-system,sans-serif;margin:0;padding:32px 22px;line-height:1.45}</style></head>
<body><h1>Falta el código de acceso</h1><p>Abre el link completo que te compartieron (termina en <b>?codigo=…</b>).</p></body></html>"""


def codigo() -> str:
    return os.environ.get("FDS_CODIGO_ACCESO", "").strip()


def es_local(scope) -> bool:
    cliente = scope.get("client")
    if not (cliente and cliente[0] in LOCALES):
        return False
    for k, v in scope.get("headers", []):
        k = k.lower()
        if k in CABECERAS_PROXY:
            return False
        if k == b"host" and v.decode("latin-1").split(":")[0].lower() not in LOCALES:
            return False
    return True


def _valido(valor) -> bool:
    c = codigo()
    return bool(c and valor) and secrets.compare_digest(str(valor).encode(), c.encode())


def _https(scope) -> bool:
    return scope.get("scheme") == "https" or any(
        k.lower() == b"x-forwarded-proto" and v.strip().lower() == b"https" for k, v in scope.get("headers", []))


def _cookie(scope):
    for k, v in scope.get("headers", []):
        if k == b"cookie":
            for parte in v.decode("latin-1").split(";"):
                clave, _, valor = parte.strip().partition("=")
                if clave == COOKIE:
                    return valor
    return None


class Acceso:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or es_local(scope):
            return await self.app(scope, receive, send)
        if not codigo():
            return await _responder(send, 403, b"Acceso solo desde este Mac", b"text/plain; charset=utf-8")
        query = dict(parse_qsl(scope.get("query_string", b"").decode("latin-1")))
        if _valido(query.get("codigo")):
            resto = urlencode({k: v for k, v in query.items() if k != "codigo"})
            destino = scope.get("path", "/") + (f"?{resto}" if resto else "")
            cookie = f"{COOKIE}={codigo()}; Path=/; Max-Age={DURACION}; HttpOnly; SameSite=Lax" + ("; Secure" if _https(scope) else "")
            return await _responder(send, 303, b"", None, [(b"location", destino.encode()), (b"set-cookie", cookie.encode())])
        if _valido(_cookie(scope)):
            return await self.app(scope, receive, send)
        return await _responder(send, 401, PAGINA.encode(), b"text/html; charset=utf-8")


async def _responder(send, status, cuerpo, tipo, extra=None):
    headers = list(extra or [])
    if tipo:
        headers.append((b"content-type", tipo))
    headers.append((b"content-length", str(len(cuerpo)).encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": cuerpo})
