"""Corre la visión del agente del recorrido sobre las fotos de Dataset Studio y deja una tabla para revisión humana.

No mide aciertos: lo que sale es lo que dicen los modelos. Sirve para que una persona corrija la tabla (o etiquete
en Studio) y así tener el set de prueba con conteo humano. Si Studio ya tiene conteos humanos, los pone al lado.

    .venv/bin/python scripts/ver_fotos_studio.py --studio ../studio/data --salida informe_fotos_studio
    (opciones: --max-usd 2, --solo-lite para no pedir la segunda opinión con Nova Pro)

Abre la base de Studio en solo lectura. Usa el perfil AWS del entorno (AWS_PROFILE=faena).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image  # noqa: E402

from faena import agente_recorrido as A  # noqa: E402

# Precio por millón de tokens (entrada, salida) en US$, como en el README.
PRECIOS = {A.MODELO_VISION: (0.33, 2.75), A.MODELO_VERIFICA: (0.80, 3.20)}


class GastoSimple:
    """Mismo contrato que agente_recorrido.Gasto, sin base de datos: suma tokens y corta en el tope."""

    def __init__(self, tope: float):
        self.tope, self.tokens = tope, {}

    def antes(self) -> None:
        if self.usd() >= self.tope:
            raise A.TopeAlcanzado(f"Se alcanzó el tope de US$ {self.tope:g}")

    def sumar(self, modelo: str, uso: dict, fotos: int = 0) -> None:
        t = self.tokens.setdefault(modelo, [0, 0])
        t[0] += uso.get("inputTokens", 0)
        t[1] += uso.get("outputTokens", 0)

    def usd(self) -> float:
        return sum((e * PRECIOS.get(m, (1, 4))[0] + s * PRECIOS.get(m, (1, 4))[1]) / 1e6
                   for m, (e, s) in self.tokens.items())


def a_jpeg(ruta: Path, lado_max: int = 1280) -> bytes:
    im = Image.open(ruta).convert("RGB")
    im.thumbnail((lado_max, lado_max))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def resumen(obs: list[dict]) -> str:
    return "; ".join(f"{o['familia']} x{o['cantidad']}{'~' if o.get('cantidad_aproximada') else ''} ({o['confianza']:.2f})"
                     for o in obs) or "nada"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--studio", type=Path, required=True, help="carpeta data de Dataset Studio")
    ap.add_argument("--salida", type=Path, default=Path("informe_fotos_studio"))
    ap.add_argument("--max-usd", type=float, default=2.0)
    ap.add_argument("--solo-lite", action="store_true")
    a = ap.parse_args()

    con = sqlite3.connect(f"file:{a.studio / 'studio.db'}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    imagenes = con.execute("SELECT id, archivo, nombre_original, categoria FROM imagenes ORDER BY id").fetchall()
    humanos: dict[str, list[str]] = {}
    for c in con.execute("SELECT imagen_id, clase_id, cantidad_fisica_confirmada f, cantidad_visible_confirmada v, "
                         "cantidad_estimada e FROM conteos WHERE origen='humano'"):
        n = c["f"] if c["f"] is not None else c["v"] if c["v"] is not None else c["e"]
        humanos.setdefault(c["imagen_id"], []).append(f"{c['clase_id']} x{n}")

    cliente, gasto = A._cliente(), GastoSimple(a.max_usd)
    a.salida.mkdir(parents=True, exist_ok=True)
    filas, crudo = [], []
    for im in imagenes:
        ruta = a.studio / "imagenes_originales" / im["archivo"]
        fila = {"imagen": im["id"], "archivo": im["nombre_original"] or im["archivo"], "categoria_studio": im["categoria"] or "",
                "conteo_humano": "; ".join(humanos.get(im["id"], [])) or "(sin etiquetar)"}
        try:
            jpg = a_jpeg(ruta)
            lite = A.ver_foto(cliente, gasto, jpg, A.MODELO_VISION)
            pro = None if a.solo_lite else A.ver_foto(cliente, gasto, jpg, A.MODELO_VERIFICA)
        except A.TopeAlcanzado as e:
            print(e)
            break
        except Exception as e:  # una foto mala no corta el resto
            fila.update(escena=f"ERROR: {e}", nova2_lite="", nova_pro="", coinciden="")
            filas.append(fila)
            continue
        fam_lite = {o["familia"] for o in lite["observaciones"]}
        fam_pro = {o["familia"] for o in pro["observaciones"]} if pro else set()
        fila.update(escena=lite["escena"], nova2_lite=resumen(lite["observaciones"]),
                    nova_pro=resumen(pro["observaciones"]) if pro else "",
                    coinciden=", ".join(sorted(fam_lite & fam_pro)) if pro else "")
        filas.append(fila)
        crudo.append({"imagen": im["id"], "lite": lite, "pro": pro})
        print(f"{im['id']}: {fila['nova2_lite']} | pro: {fila['nova_pro']}  (US$ {gasto.usd():.3f})")

    campos = ["imagen", "archivo", "categoria_studio", "conteo_humano", "escena", "nova2_lite", "nova_pro", "coinciden"]
    with open(a.salida / "tabla.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos + ["correccion_humana"])
        w.writeheader()
        for r in filas:
            w.writerow({**r, "correccion_humana": ""})
    (a.salida / "crudo.json").write_text(json.dumps(crudo, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n{len(filas)} fotos · US$ {gasto.usd():.3f} · {a.salida / 'tabla.csv'}")


if __name__ == "__main__":
    main()
