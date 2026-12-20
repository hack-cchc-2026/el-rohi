"""Cálculos puros de ROHI: costo de cada llamada a un modelo de IA, según su precio de lista."""
from __future__ import annotations

# Precios de lista de la API de Claude, en US$ por millón de tokens (entrada, salida), para prompts ≤ 100k tokens.
# Los tokens de razonamiento se cobran como salida. Modelo desconocido → no se inventa un precio (None).
# US$ por millón de tokens (entrada, salida). Nova Lite: precio bajo demanda de Bedrock (referencial; confirmar en la consola).
PRECIOS_IA_USD_MTOK = {"claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50),
                       "amazon.nova-lite-v1:0": (0.06, 0.24), "us.amazon.nova-lite-v1:0": (0.06, 0.24),
                       # Bedrock bajo demanda, perfiles globales (referencial; confirmar en la consola de AWS)
                       "global.anthropic.claude-sonnet-4-6": (3.0, 15.0),
                       "global.anthropic.claude-haiku-4-5-20251001-v1:0": (1.0, 5.0),
                       "us.amazon.nova-pro-v1:0": (0.80, 3.20),
                       # Nova 2 Lite, lista oficial de precios de AWS (us-east-2, 19/12/2026)
                       "us.amazon.nova-2-lite-v1:0": (0.33, 2.75),
                       "qwen.qwen3-vl-235b-a22b": (0.53, 2.66), "google.gemma-3-27b-it": (0.23, 0.38)}


def costo_ia_usd(modelo: str, tokens_entrada: int, tokens_salida: int) -> float | None:
    precio = PRECIOS_IA_USD_MTOK.get(modelo)
    if precio is None:
        return None
    return (max(0, tokens_entrada) * precio[0] + max(0, tokens_salida) * precio[1]) / 1_000_000
