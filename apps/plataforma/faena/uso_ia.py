"""
Gasto en IA: cada llamada a la API de Claude deja su uso real de tokens (lo que informa la API) y su costo
calculado con la tabla de precios de `dominio`. Así la oficina ve cuánto costó cada recorrido y cada pregunta,
y se puede fijar un tope mensual (FAENA_IA_TOPE_MES_USD).
"""
from __future__ import annotations

from datetime import datetime

from . import config
from . import dominio as D
from .db import DB, hoy_chile

MENSAJE_TOPE = ("Se alcanzó el tope mensual de gasto en IA configurado para la obra (FAENA_IA_TOPE_MES_USD). "
                "La IA queda en pausa hasta el próximo mes o hasta que la oficina suba el tope en .env.")


def _clp(usd: float) -> int:
    return round(usd * config.USD_CLP)


def _fecha(db: DB) -> str:
    return (hoy_chile() if db.get_config("reloj") == "real" else db.hoy()).isoformat()


class Acumulador:
    """Suma el uso de varias llamadas (un recorrido o una pregunta con varios pasos) y lo guarda al cerrar."""

    def __init__(self, db: DB, origen: str, ref: str, modelo: str):
        self.db, self.origen, self.ref, self.modelo = db, origen, ref, modelo
        self.entrada = self.salida = self.fotos = self.llamadas = 0
        self.cerrado = False

    def sumar(self, uso: dict, fotos: int = 0) -> None:
        # Se cobra como entrada todo lo leído, incluida la caché (si la hubiera); estimación conservadora.
        self.entrada += int(uso.get("input_tokens", 0) or 0) + int(uso.get("cache_creation_input_tokens", 0) or 0) \
            + int(uso.get("cache_read_input_tokens", 0) or 0)
        self.salida += int(uso.get("output_tokens", 0) or 0)
        self.fotos += fotos
        self.llamadas += 1

    def resumen(self) -> dict:
        usd = 0.0 if self.modelo == "mock" else D.costo_ia_usd(self.modelo, self.entrada, self.salida)
        return {"modelo": self.modelo, "llamadas": self.llamadas, "fotos": self.fotos,
                "tokens_entrada": self.entrada, "tokens_salida": self.salida,
                "usd": None if usd is None else round(usd, 5), "clp": None if usd is None else _clp(usd)}

    def cerrar(self) -> dict:
        r = self.resumen()
        if not self.cerrado and self.llamadas and self.modelo != "mock":
            self.db.ejecutar("INSERT INTO uso_ia (ts, fecha, origen, ref, modelo, tokens_entrada, tokens_salida, fotos, costo_usd) "
                             "VALUES (?,?,?,?,?,?,?,?,?)",
                             (datetime.now().isoformat(timespec="seconds"), _fecha(self.db), self.origen, self.ref, self.modelo,
                              self.entrada, self.salida, self.fotos, r["usd"] or 0.0))
        self.cerrado = True
        return r


def resumen_mes(db: DB) -> dict:
    mes = _fecha(db)[:7]
    filas = db.q("SELECT origen, COUNT(*) n, COALESCE(SUM(costo_usd),0) usd, COALESCE(SUM(fotos),0) fotos "
                 "FROM uso_ia WHERE substr(fecha,1,7)=? GROUP BY origen", (mes,))
    por = {f["origen"]: {"veces": f["n"], "usd": round(f["usd"], 4), "clp": _clp(f["usd"]), "fotos": f["fotos"]} for f in filas}
    total = sum(f["usd"] for f in filas)
    tope = config.IA_TOPE_MES_USD
    return {"mes": mes, "usd": round(total, 4), "clp": _clp(total), "por_origen": por,
            "tope_usd": tope or None, "tope_clp": _clp(tope) if tope else None,
            "tope_alcanzado": bool(tope) and total >= tope, "usd_clp": config.USD_CLP,
            "fotos_por_zona": config.VISION_FOTOS_ZONA, "fotos_por_recorrido": config.VISION_FOTOS_RECORRIDO}


def tope_alcanzado(db: DB) -> bool:
    return resumen_mes(db)["tope_alcanzado"]
