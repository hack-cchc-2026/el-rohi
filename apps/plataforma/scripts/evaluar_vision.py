"""Mide la visión del agente contra docs/vision_etiquetas_prueba.json, por modelo.

Uso (desde apps/plataforma, tiene costo en Bedrock):
  python scripts/evaluar_vision.py --carpeta RUTA_FOTOS --modelos us.amazon.nova-2-lite-v1:0,qwen.qwen3-vl-235b-a22b
Cuenta como acierto la familia que está en las etiquetas; como invención la que el modelo nombra y no está.
Solo se puntúan familias del catálogo y fierro_barras (lo que se quiere distinguir de perfil y plancha).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from faena import agente_recorrido as A  # noqa: E402
from faena import obra_corinto as O  # noqa: E402
from faena.db import DB  # noqa: E402
from faena import config  # noqa: E402

PUNTUADAS = set(O.FAMILIAS) | {"fierro_barras"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--carpeta", required=True)
    ap.add_argument("--modelos", required=True)
    ap.add_argument("--etiquetas", default=str(Path(__file__).resolve().parents[3] / "docs/vision_etiquetas_prueba.json"))
    a = ap.parse_args()
    et = json.loads(Path(a.etiquetas).read_text(encoding="utf-8"))["fotos"]
    cliente = A._cliente()
    db = DB(config.DB_PATH)
    tabla = []
    for modelo in a.modelos.split(","):
        g = A.Gasto(db, "evaluacion")
        vp = fp = fn = 0
        detalle = []
        for nombre, ref in et.items():
            img = Path(a.carpeta, nombre).read_bytes()
            try:
                r = A.ver_foto(cliente, g, img, modelo)
            except Exception as e:
                detalle.append(f"{nombre}: ERROR {str(e)[:80]}")
                continue
            vistos = {o["familia"]: o for o in r["observaciones"] if o["familia"] in PUNTUADAS and o["confianza"] >= 0.5}
            esp = set(ref["presentes"]) & PUNTUADAS
            vp += len(esp & set(vistos)); fn += len(esp - set(vistos)); fp += len(set(vistos) - esp)
            cont = {f: vistos[f]["cantidad"] for f in ref.get("conteos", {}) if f in vistos}
            detalle.append(f"{nombre}: vio {sorted(vistos)} · faltó {sorted(esp - set(vistos))} · "
                           f"inventó {sorted(set(vistos) - esp)} · conteos {cont} (ref {ref.get('conteos', {})})")
        tabla.append((modelo, vp, fn, fp, g.resumen()["usd"]))
        print(f"\n== {modelo}\n" + "\n".join(detalle), flush=True)
        g.cerrar()
    print("\nModelo | aciertos | no vistos | inventados | US$")
    for m, vp, fn, fp, usd in tabla:
        print(f"{m} | {vp} | {fn} | {fp} | {usd:.4f}")


if __name__ == "__main__":
    main()
