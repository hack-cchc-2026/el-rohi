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
    # Un .env anterior con variables FAENA_* sigue funcionando: cada una vale como su ROHI_* si esa no está.
    for k, v in list(os.environ.items()):
        if k.startswith("FAENA_"):
            os.environ.setdefault("ROHI_" + k[len("FAENA_"):], v)


_cargar_env()


def _get(nombre: str, defecto: str) -> str:
    return os.environ.get(nombre, defecto)


# "demo" = sin IA (planificador por reglas, rotulado). "ia" = modelo de lenguaje real con tool calling.
MODO = _get("ROHI_MODO", "demo").lower()
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY", "")
# Proveedor del agente de chat: "anthropic" (API directa, necesita ANTHROPIC_API_KEY) o "bedrock" (Converse API con
# las credenciales AWS del .env o el perfil de AWS CLI). ROHI_BEDROCK_LLM_MODEL elige el modelo; si falta, usa el de visión.
IA_PROVEEDOR = _get("ROHI_IA_PROVEEDOR", "anthropic").lower()
LLM_MODELO = _get("ROHI_LLM_MODEL", "claude-sonnet-5-5")
VISION_MODELO = _get("ROHI_VISION_MODEL", "claude-haiku-5-5")
VISION_PROVEEDOR = _get("ROHI_VISION_PROVEEDOR", "bedrock").lower()  # bedrock (por defecto) | anthropic | mock (sin IA)
# Visión con Amazon Bedrock (Converse API). Usa las claves AWS de este .env o, si faltan, el perfil de AWS CLI
# (AWS_PROFILE, por ejemplo "faena"). El usuario o rol necesita el permiso bedrock:InvokeModel sobre el modelo.
BEDROCK_REGION = _get("ROHI_BEDROCK_REGION", "us-east-2")
BEDROCK_MODELO = _get("ROHI_BEDROCK_MODEL", "amazon.nova-lite-v1:0")
# Sin claves ni perfil en el entorno, Bedrock usa el perfil "faena" de AWS CLI.
if VISION_PROVEEDOR == "bedrock" and not (os.environ.get("AWS_PROFILE") or os.environ.get("AWS_ACCESS_KEY_ID")):
    os.environ["AWS_PROFILE"] = "faena"
BEDROCK_LLM_MODELO = _get("ROHI_BEDROCK_LLM_MODEL", "") or BEDROCK_MODELO
# Control de gasto de la visión: fotos que se envían a la IA por zona y por recorrido, y su tamaño (lado mayor, px).
VISION_FOTOS_ZONA = int(_get("ROHI_VISION_FOTOS_ZONA", "8"))
VISION_FOTOS_RECORRIDO = int(_get("ROHI_VISION_FOTOS_RECORRIDO", "60"))
VISION_LADO = int(_get("ROHI_VISION_LADO", "768"))
# Tope mensual de gasto en IA (US$), 20 por defecto. 0 = sin tope (no recomendado). Al alcanzarlo, la IA se detiene y ROHI avisa.
IA_TOPE_MES_USD = float(_get("ROHI_IA_TOPE_MES_USD", "20"))
# Tipo de cambio que se usa solo para mostrar el gasto en pesos (referencial, se ajusta en .env).
USD_CLP = float(_get("ROHI_USD_CLP", "950"))

_DB_NUEVA = RAIZ / "datos" / "rohi.db"
_DB_ANTERIOR = RAIZ / "datos" / "faena.db"   # nombre previo de la base: se sigue usando si existe
DB_PATH = Path(_get("ROHI_DB", str(_DB_ANTERIOR if _DB_ANTERIOR.exists() and not _DB_NUEVA.exists() else _DB_NUEVA)))
HOST = _get("ROHI_HOST", "127.0.0.1")   # solo este equipo; Docker fija 0.0.0.0 dentro del contenedor
# Acceso desde el celular por la wifi (cámara del recorrido). Apagado salvo ROHI_PLATAFORMA_LAN=1.
# Encendido: escucha en todas las interfaces y exige un código de acceso a todo lo que no venga de este equipo.
# El código sale de ROHI_CODIGO_ACCESO o se genera al azar en cada inicio. HTTP sin cifrar: solo en una wifi de confianza.
PLATAFORMA_LAN = _get("ROHI_PLATAFORMA_LAN", "0") == "1"
CODIGO_ACCESO = _get("ROHI_CODIGO_ACCESO", "").strip() or secrets.token_hex(4)
if PLATAFORMA_LAN:
    HOST = "0.0.0.0"
PORT = int(_get("ROHI_PORT", "8000"))

# Claves AWS opcionales (si faltan se usa el perfil de AWS CLI). Van SOLO en .env.
AWS_ACCESS_KEY_ID = _get("AWS_ACCESS_KEY_ID", "")
AWS_SECRET_ACCESS_KEY = _get("AWS_SECRET_ACCESS_KEY", "")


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
