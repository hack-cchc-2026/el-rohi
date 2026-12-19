"""
Intérprete por reglas para el MODO DEMO (sin IA). Está rotulado como tal en la API y en la interfaz.
Entiende el español chileno de obra lo suficiente para los escenarios de la demo; el modo IA usa el LLM.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from .db import DB
from .herramientas import Ctx, norm, norm_medidas, search_material_catalog

NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
           "nueve": 9, "diez": 10, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50,
           "sesenta": 60, "cien": 100, "ciento": 100, "doscientos": 200}
DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
UNIDADES = r"(sacos?|planchas?|placas?|kilos?|kg|barras?|unidades?|un|m3|metros? cubicos?|rollos?|cajas?|bidones?|tiras?|tubos?|pallets?)"
PALABRAS_RETIRO = ("saque", "saco de bodega", "retire", "retiro", "me llevo", "lleve", "voy a sacar", "sacamos", "sacando")


def detectar_intencion(texto: str) -> str:
    t = norm(texto)
    if re.search(r"\bsol-\d{4}\b", t) and any(p in t for p in ("cotiz", "compar")):
        return "comparar_cotizaciones"
    if re.search(r"\bparad[oa]s?\b|detenid|sin uso|sin usar|ocios|desuso|inmoviliz|plata perdida|botando plata", t):
        return "plata_parada"
    if any(re.search(rf"\b{p}\b", t) for p in PALABRAS_RETIRO):
        return "retiro_bodega"
    if any(p in t for p in ("que hay pendiente", "estado", "como va", "resumen", "que alertas")) and not re.search(r"\d", t):
        return "estado"
    return "solicitud"


def _es_fraccion(m: re.Match) -> bool:
    """'3/4', '5/8', '1/2', '3/32' son medidas en pulgadas (pernos, electrodos), no fechas."""
    num, den = m.group(1), m.group(2)
    return not m.group(3) and len(num) == 1 and int(den) in (2, 4, 8, 16, 32) and int(num) < int(den)


def interpretar_fecha(texto: str, hoy: date) -> date | None:
    t = norm(texto)
    m = next((x for x in re.finditer(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", t) if not _es_fraccion(x)), None)
    if m:
        d, mth = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else hoy.year
        y = y + 2000 if y < 100 else y
        try:
            f = date(y, mth, d)
            return f if f >= hoy or m.group(3) else date(y + 1, mth, d)
        except ValueError:
            pass
    if "pasado manana" in t:
        return hoy + timedelta(days=2)
    if re.search(r"\b(manana|pa manana|para manana)\b", t):
        return hoy + timedelta(days=1)
    if re.search(r"\b(hoy|urgente|altiro|al tiro)\b", t):
        return hoy
    if re.search(r"(la otra semana|proxima semana|semana que viene)", t):
        return hoy + timedelta(days=7 - hoy.weekday())
    for nombre, wd in DIAS.items():
        if re.search(rf"\b{nombre}\b", t):
            delta = (wd - hoy.weekday()) % 7
            return hoy + timedelta(days=delta or 7)
    return None


def interpretar_partida(db: DB, texto: str) -> str | None:
    t = f" {norm(texto)} "
    mejor, largo = None, 0
    for p in db.q("SELECT codigo, nombre, alias FROM partidas"):
        cods = [p["codigo"].lower()] + [norm(a) for a in json.loads(p["alias"] or "[]")]
        for a in cods:
            if f" {a} " in t and len(a) > largo:
                mejor, largo = p["codigo"], len(a)
    return mejor


def _numero(tok: str) -> float | None:
    tok = tok.replace(",", ".")
    if re.fullmatch(r"\d+(\.\d+)?", tok):
        return float(tok)
    return NUMEROS.get(tok)


def extraer_lineas(ctx: Ctx, texto: str, no_encontrados: list | None = None) -> list[dict]:
    """Devuelve [{material, cantidad, texto, candidatos}] a partir de frases como '50 sacos de cemento, 30 planchas OSB 11 y ...'.
    Los pedidos con cantidad que no calzan con el catálogo de la obra se agregan a `no_encontrados` (nunca se inventa un código)."""
    t = norm_medidas(norm(texto))
    t = re.sub(r"\bpa(?:'l|l)?\b|\bpara el\b|\bpara\b", " pa ", t)
    segmentos = [s.strip() for s in re.split(r",|;|\by\b|\be\b|\+", t) if s.strip()]
    lineas = []
    for seg in segmentos:
        toks = seg.split()
        idx = next((i for i, tk in enumerate(toks) if _numero(tk) is not None and
                    (i + 1 < len(toks) and (re.fullmatch(UNIDADES, toks[i + 1]) or not re.fullmatch(r"\d+", toks[i + 1])))), None)
        if idx is None:
            continue
        cantidad = _numero(toks[idx])
        resto = " ".join(toks[:idx] + toks[idx + 1:])
        resto = re.sub(rf"^{UNIDADES}\b", "", " ".join(toks[idx + 1:])).strip() or resto
        resto = re.split(r"\bpa\b", resto)[0].strip() or resto
        cand = search_material_catalog(ctx, resto)["candidatos"]
        if cand:
            lineas.append({"material": cand[0]["codigo"], "nombre": cand[0]["nombre"], "unidad": cand[0]["unidad"],
                           "cantidad": cantidad, "texto": seg, "confianza": cand[0]["puntaje"], "alternativas": cand[1:]})
        elif no_encontrados is not None and resto:
            no_encontrados.append({"cantidad": cantidad, "texto": f"{cantidad:g} {resto}".strip()})
    return lineas


def detectar_solicitud_id(texto: str) -> str | None:
    m = re.search(r"\bsol-?(\d{1,4})\b", norm(texto))
    return f"SOL-{int(m.group(1)):04d}" if m else None
