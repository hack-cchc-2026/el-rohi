"""Canal WhatsApp (Twilio): números, firma del webhook, formato y procesamiento de mensajes entrantes."""
import json

import pytest

from faena import agente as AG
from faena import canales as C
from faena import semilla
from faena.db import DB


class CanalFalso(C.ChannelAdapter):
    def __init__(self):
        self.enviados = []

    def enviar(self, destino, texto):
        self.enviados.append((destino, texto))
        return {"ok": True}


@pytest.fixture()
def db(tmp_path):
    d = DB(tmp_path / "faena_test.db")
    semilla.cargar(d)
    AG._agentes.clear()
    contactos = tmp_path / "contactos.json"
    contactos.write_text(json.dumps([
        {"telefono": "+56 9 8765 4321", "nombre": "Ana Terreno", "rol": "jefe_terreno", "partida_habitual": "P-02"},
        {"telefono": "912340000", "nombre": "Rol Inventado", "rol": "gerente"},          # rol inválido → se ignora
    ]), encoding="utf-8")
    assert C.sincronizar_contactos(d, contactos) == 1
    return d


def test_normalizar_telefono():
    assert C.normalizar_telefono("whatsapp:+56 9 8765 4321") == "+56987654321"
    assert C.normalizar_telefono("987654321") == "+56987654321"
    assert C.normalizar_telefono("+1 (415) 523-8886") == "+14155238886"


def test_firma_twilio_valida_y_detecta_alteraciones():
    url, params = "https://obra.example/api/whatsapp/twilio", {"From": "whatsapp:+56987654321", "Body": "hola", "NumMedia": "0"}
    firma = C.firma_twilio("token-de-prueba", url, params)
    assert C.firma_valida("token-de-prueba", url, params, firma)
    assert not C.firma_valida("token-de-prueba", url, {**params, "Body": "otra cosa"}, firma)
    assert not C.firma_valida("otro-token", url, params, firma)
    assert not C.firma_valida("token-de-prueba", url, params, "")


def test_formato_whatsapp():
    assert C.a_whatsapp("Compré a **Aceros del Centro**.") == ["Compré a *Aceros del Centro*."]
    partes = C.a_whatsapp("\n".join(["línea de prueba"] * 200), maximo=500)
    assert len(partes) > 1 and all(len(p) <= 500 for p in partes)


def test_whatsapp_numero_registrado_hace_pedido(db):
    canal = CanalFalso()
    r = C.procesar_entrante(db, canal, {"From": "whatsapp:+56987654321", "Body":
                                        "necesito 10 perfiles cuadrados de 100x100x3 pal viernes pa la estructura del bloque C"})
    assert r == {"estado": "respondido", "usuario": "Ana Terreno"}
    assert canal.enviados and canal.enviados[0][0] == "+56987654321" and "SOL-0021" in canal.enviados[0][1]
    assert db.uno("SELECT solicitante FROM solicitudes WHERE id='SOL-0021'")["solicitante"] == "Ana Terreno"
    # queda en la conversación del canal (el panel la muestra en vivo)
    assert db.uno("SELECT COUNT(*) n FROM conversacion WHERE sesion='wa-+56987654321'")["n"] == 2


def test_whatsapp_numero_desconocido_no_se_procesa(db):
    canal = CanalFalso()
    n = db.uno("SELECT COUNT(*) n FROM solicitudes")["n"]
    r = C.procesar_entrante(db, canal, {"From": "whatsapp:+56911112222", "Body": "necesito 50 sacos de cemento pa mañana"})
    assert r["estado"] == "numero_no_registrado"
    assert "no está registrado" in canal.enviados[0][1]
    assert db.uno("SELECT COUNT(*) n FROM solicitudes")["n"] == n
