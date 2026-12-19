"""Configuración por variables de entorno (y archivo .env opcional en la raíz del proyecto)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env() -> None:
    archivo = RAIZ / ".env"
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        k, v = linea.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_cargar_env()


def _get(nombre: str, defecto: str) -> str:
    return os.environ.get(nombre, defecto)


# "demo" = sin IA (planificador por reglas, rotulado). "ia" = modelo de lenguaje real con tool calling.
MODO = _get("FAENA_MODO", "demo").lower()
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY", "")
# Proveedor del agente de chat: "anthropic" (API directa, necesita ANTHROPIC_API_KEY) o "bedrock" (Converse API con
# las credenciales AWS del .env o el perfil de AWS CLI). FAENA_BEDROCK_LLM_MODEL elige el modelo; si falta, usa el de visión.
IA_PROVEEDOR = _get("FAENA_IA_PROVEEDOR", "anthropic").lower()
LLM_MODELO = _get("FAENA_LLM_MODEL", "claude-sonnet-5-5")
VISION_MODELO = _get("FAENA_VISION_MODEL", "claude-haiku-5-5")
VISION_PROVEEDOR = _get("FAENA_VISION_PROVEEDOR", "bedrock").lower()  # bedrock (por defecto) | anthropic | mock (sin IA)
# Visión con Amazon Bedrock (Converse API). Usa las claves AWS de este .env o, si faltan, el perfil de AWS CLI
# (AWS_PROFILE, por ejemplo "faena"). El usuario o rol necesita el permiso bedrock:InvokeModel sobre el modelo.
BEDROCK_REGION = _get("FAENA_BEDROCK_REGION", "us-east-2")
BEDROCK_MODELO = _get("FAENA_BEDROCK_MODEL", "amazon.nova-lite-v1:0")
# Sin claves ni perfil en el entorno, Bedrock usa el perfil "faena" de AWS CLI (el mismo de apps/vision/bedrock_real.py).
if VISION_PROVEEDOR == "bedrock" and not (os.environ.get("AWS_PROFILE") or os.environ.get("AWS_ACCESS_KEY_ID")):
    os.environ["AWS_PROFILE"] = "faena"
BEDROCK_LLM_MODELO = _get("FAENA_BEDROCK_LLM_MODEL", "") or BEDROCK_MODELO
# Control de gasto de la visión: fotos que se envían a la IA por zona y por recorrido, y su tamaño (lado mayor, px).
VISION_FOTOS_ZONA = int(_get("FAENA_VISION_FOTOS_ZONA", "8"))
VISION_FOTOS_RECORRIDO = int(_get("FAENA_VISION_FOTOS_RECORRIDO", "60"))
VISION_LADO = int(_get("FAENA_VISION_LADO", "768"))
# Tope mensual de gasto en IA (US$), 20 por defecto. 0 = sin tope (no recomendado). Al alcanzarlo, la IA se detiene y FAENA avisa.
IA_TOPE_MES_USD = float(_get("FAENA_IA_TOPE_MES_USD", "20"))
# Tipo de cambio que se usa solo para mostrar el gasto en pesos (referencial, se ajusta en .env).
USD_CLP = float(_get("FAENA_USD_CLP", "950"))

# operacion = fecha real, sin movimientos de ejemplo, sin controles de demo · demo = guion del pitch (fecha simulada)
ENTORNO = _get("FAENA_ENTORNO", "operacion").lower()
ES_DEMO = ENTORNO == "demo"
DB_PATH = Path(_get("FAENA_DB", str(RAIZ / "datos" / ("faena_demo.db" if ES_DEMO else "faena.db"))))
# Quién escribe desde el chat del panel en operación (la oficina). Terreno escribe por WhatsApp.
USUARIO_PANEL = _get("FAENA_USUARIO_PANEL", "María González")
MONITOR_SEGUNDOS = int(_get("FAENA_MONITOR_SEG", "60"))   # 0 = desactivado (se ejecuta a mano o al mover el reloj)
HOST = _get("FAENA_HOST", "127.0.0.1")   # solo este equipo; Docker fija 0.0.0.0 dentro del contenedor
# Acceso desde el iPhone por la wifi (cámara del recorrido diario). Apagado salvo FAENA_PLATAFORMA_LAN=1.
# Encendido: escucha en todas las interfaces y exige un código de acceso a todo lo que no venga de este Mac.
# El código sale de FAENA_CODIGO_ACCESO o se genera al azar en cada inicio. HTTP sin cifrar: solo en una wifi de confianza.
PLATAFORMA_LAN = _get("FAENA_PLATAFORMA_LAN", "0") == "1"
CODIGO_ACCESO = _get("FAENA_CODIGO_ACCESO", "").strip() or secrets.token_hex(4)
if PLATAFORMA_LAN:
    HOST = "0.0.0.0"
PORT = int(_get("FAENA_PORT", "8000"))
MAX_ITERACIONES_AGENTE = int(_get("FAENA_MAX_ITER", "12"))

# Respaldo de fotos en Amazon S3 (apagado si falta el bucket o las claves). Las claves van SOLO en .env.
S3_BUCKET = _get("FAENA_S3_BUCKET", "")
S3_REGION = _get("FAENA_S3_REGION", "")
S3_PREFIJO = _get("FAENA_S3_PREFIJO", "")          # por defecto, el nombre de la obra
AWS_ACCESS_KEY_ID = _get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = _get("AWS_SECRET_ACCESS_KEY", "")

# Canal WhatsApp vía Twilio (sandbox o número aprobado). Las claves van SOLO en .env, nunca en el código.
TWILIO_ACCOUNT_SID = _get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = _get("TWILIO_AUTH_TOKEN", "")
TWILIO_WHATSAPP_FROM = _get("TWILIO_WHATSAPP_FROM", "")      # sandbox: whatsapp:+14155238886
# Dirección pública con la que Twilio llama al webhook (p. ej. https://xxxx.trycloudflare.com). Si se deja vacía,
# se deduce de los encabezados del túnel. Se usa para validar la firma de Twilio.
URL_PUBLICA = _get("FAENA_URL_PUBLICA", "").rstrip("/")


def whatsapp_configurado() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_WHATSAPP_FROM)


def vision_real() -> bool:
    """True si el recorrido usa un modelo de visión de verdad (no las respuestas de ejemplo)."""
    if VISION_PROVEEDOR == "anthropic":
        return bool(ANTHROPIC_API_KEY)
    return VISION_PROVEEDOR == "bedrock"


def vision_modelo() -> str:
    """Modelo de visión en uso: es el que se registra en el gasto de IA."""
    if not vision_real():
        return "mock"
    return BEDROCK_MODELO if VISION_PROVEEDOR == "bedrock" else VISION_MODELO


def etiqueta_vision() -> str:
    if VISION_PROVEEDOR=='vision_local':return 'Vision · Bedrock por autorización'
    if not vision_real():
        return "Visión: modo demo (respuestas de ejemplo)"
    if VISION_PROVEEDOR == "bedrock":
        return f"Visión: Amazon Bedrock · {BEDROCK_MODELO}"
    return f"Visión: {VISION_MODELO}"


def modo_ia_activo() -> bool:
    if MODO != "ia":
        return False
    return IA_PROVEEDOR == "bedrock" or bool(ANTHROPIC_API_KEY)


def llm_modelo() -> str:
    """Modelo del agente de chat: es el que se registra en el gasto de IA."""
    return BEDROCK_LLM_MODELO if IA_PROVEEDOR == "bedrock" else LLM_MODELO


def etiqueta_modo() -> str:
    if modo_ia_activo():
        return f"IA activa – {'Amazon Bedrock · ' if IA_PROVEEDOR == 'bedrock' else ''}{llm_modelo()}"
    if MODO == "ia":
        return "Modo demo – sin IA (falta ANTHROPIC_API_KEY)"
    return "Modo demo – sin IA"
