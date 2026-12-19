"""
Canales de mensajería (ChannelAdapter). La gente de obra escribe por el canal que ya usa; el agente responde por el mismo.

- PanelWeb: el chat simulado del panel (siempre disponible).
- WhatsAppTwilio: WhatsApp real a través de Twilio (sandbox o número aprobado).
  Twilio llama a POST /api/whatsapp/twilio con el mensaje; FAENA valida la firma, identifica a la persona por su
  número (contactos de la obra), pasa el texto al agente y responde por la API de Twilio.

Los números reales de las personas NO van en el código: se guardan en datos/contactos_whatsapp.json (fuera del repositorio).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import requests

from . import config
from .db import DB
from .eventos import registrar

ROLES_VALIDOS = {"jefe_terreno", "bodeguero", "administradora_obra", "profesional_terreno", "adquisiciones"}
ARCHIVO_CONTACTOS = config.RAIZ / "datos" / "contactos_whatsapp.json"


# ------------------------------------------------------------------------------------------ funciones puras
def normalizar_telefono(t: str) -> str:
    """'whatsapp:+56 9 1234 5678' / '+56912345678' / '912345678' → '+56912345678' (Chile por defecto)."""
    t = (t or "").strip().lower().removeprefix("whatsapp:")
    dig = re.sub(r"\D", "", t)
    if not dig:
        return ""
    if len(dig) == 9 and dig.startswith("9"):       # celular chileno sin código de país
        dig = "56" + dig
    return "+" + dig


def firma_twilio(auth_token: str, url: str, params: dict) -> str:
    """Firma X-Twilio-Signature: HMAC-SHA1(url + params ordenados por nombre, concatenados nombre+valor), en base64."""
    datos = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    return base64.b64encode(hmac.new(auth_token.encode(), datos.encode(), hashlib.sha1).digest()).decode()


def firma_valida(auth_token: str, url: str, params: dict, firma: str) -> bool:
    return bool(auth_token and firma) and hmac.compare_digest(firma_twilio(auth_token, url, params), firma)


def a_whatsapp(texto: str, maximo: int = 1500) -> list[str]:
    """Markdown del agente → formato de WhatsApp (*negrita*), partido en mensajes de hasta `maximo` caracteres."""
    t = re.sub(r"\*\*(.+?)\*\*", r"*\1*", texto or "").strip()
    partes, actual = [], ""
    for linea in t.split("\n"):
        if len(actual) + len(linea) + 1 > maximo and actual:
            partes.append(actual.rstrip())
            actual = ""
        actual += linea + "\n"
    if actual.strip():
        partes.append(actual.rstrip())
    return partes or [""]


# ------------------------------------------------------------------------------------------ contactos
def leer_contactos(archivo: Path = ARCHIVO_CONTACTOS) -> list[dict]:
    if not archivo.exists():
        return []
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    contactos = []
    for c in datos if isinstance(datos, list) else datos.get("contactos", []):
        tel = normalizar_telefono(str(c.get("telefono", "")))
        rol = c.get("rol", "")
        if tel and c.get("nombre") and rol in ROLES_VALIDOS:
            contactos.append({"telefono": tel, "nombre": c["nombre"].strip(), "rol": rol, "partida_habitual": c.get("partida_habitual")})
    return contactos


def sincronizar_contactos(db: DB, archivo: Path = ARCHIVO_CONTACTOS) -> int:
    """Agrega o actualiza a las personas del archivo de contactos en la tabla usuarios (se llama al iniciar y tras reiniciar la demo)."""
    contactos = leer_contactos(archivo)
    for i, c in enumerate(contactos, start=1):
        db.ejecutar("DELETE FROM usuarios WHERE telefono=? OR nombre=?", (c["telefono"], c["nombre"]))
        db.ejecutar("INSERT INTO usuarios VALUES (?,?,?,?,?)", (f"WA{i}", c["nombre"], c["rol"], c["telefono"], c["partida_habitual"]))
    return len(contactos)


def usuario_por_telefono(db: DB, telefono: str) -> dict | None:
    tel = normalizar_telefono(telefono)
    for u in db.q("SELECT * FROM usuarios WHERE telefono IS NOT NULL"):
        if normalizar_telefono(u["telefono"]) == tel:
            return u
    return None


# ------------------------------------------------------------------------------------------ adaptadores
class ChannelAdapter:
    nombre = "canal"

    def enviar(self, destino: str, texto: str) -> dict:
        raise NotImplementedError


class PanelWeb(ChannelAdapter):
    """El panel recibe la respuesta en la misma llamada HTTP; no hay nada que enviar."""
    nombre = "panel"

    def enviar(self, destino: str, texto: str) -> dict:
        return {"ok": True}


@dataclass
class WhatsAppTwilio(ChannelAdapter):
    account_sid: str
    auth_token: str
    remitente: str            # 'whatsapp:+14155238886' en el sandbox
    nombre = "whatsapp"

    @classmethod
    def desde_config(cls) -> "WhatsAppTwilio | None":
        if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_WHATSAPP_FROM):
            return None
        rem = config.TWILIO_WHATSAPP_FROM
        return cls(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN, rem if rem.startswith("whatsapp:") else f"whatsapp:{rem}")

    def enviar(self, destino: str, texto: str) -> dict:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        resultados = []
        for parte in a_whatsapp(texto):
            r = requests.post(url, auth=(self.account_sid, self.auth_token), timeout=20,
                              data={"From": self.remitente, "To": f"whatsapp:{normalizar_telefono(destino)}", "Body": parte})
            resultados.append({"status": r.status_code, "sid": (r.json() if r.content else {}).get("sid")})
            if r.status_code >= 300:
                return {"ok": False, "error": r.text[:300], "partes": resultados}
        return {"ok": True, "partes": resultados}


# ------------------------------------------------------------------------------------------ recepción
def procesar_entrante(db: DB, canal: ChannelAdapter, params: dict) -> dict:
    """Procesa un mensaje entrante de WhatsApp (ya validado). Devuelve qué se hizo; la respuesta sale por `canal`."""
    from .agente import procesar_mensaje

    tel = normalizar_telefono(params.get("From", ""))
    texto = (params.get("Body") or "").strip()
    u = usuario_por_telefono(db, tel)
    if not u:
        registrar(db, "percepcion", "whatsapp_rechazado", {"telefono": tel[:-4] + "XXXX"}, None, [],
                  "Mensaje de un número que no está registrado en la obra", "canal")
        canal.enviar(tel, "Hola 👷 Este número no está registrado en la obra, así que no puedo tomar pedidos desde aquí. "
                          "Pídele a la administración que te agregue.")
        return {"estado": "numero_no_registrado"}
    if int(params.get("NumMedia") or 0) and not texto:
        canal.enviar(tel, "Por ahora leo solo mensajes de texto por WhatsApp. Escríbeme el pedido, por ejemplo: "
                          "«20 sacos de cemento pa'l jueves, moldajes lote 2».")
        return {"estado": "solo_texto", "usuario": u["nombre"]}
    if not texto:
        return {"estado": "vacio"}
    res = procesar_mensaje(db, u["nombre"], texto, f"wa-{tel}")
    envio = canal.enviar(tel, res["respuesta"])
    if not envio.get("ok"):
        registrar(db, "error", "whatsapp_envio", {"usuario": u["nombre"]}, envio, [], "No se pudo enviar la respuesta por WhatsApp", "canal")
    return {"estado": "respondido" if envio.get("ok") else "error_envio", "usuario": u["nombre"]}


def procesar_en_segundo_plano(db: DB, canal: ChannelAdapter, params: dict) -> None:
    """Twilio exige responder el webhook en pocos segundos; el agente (sobre todo con IA) puede tardar más."""
    threading.Thread(target=procesar_entrante, args=(db, canal, params), daemon=True).start()
