"""Corre la visión del agente (Nova Pro + segunda opinión y conteo de Qwen) sobre datos/dataset_recorrido
y guarda resultado_medicion.json. Tiene costo en Bedrock (unos US$ 0,11 por 25 fotos). Uso: python scripts/medir_dataset.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from faena import agente_recorrido as A, obra_corinto as O, config
from faena.db import DB
P = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / "datos/dataset_recorrido"; et = json.loads((P / "etiquetas.json").read_text(encoding="utf-8"))["fotos"]
c = A._cliente(); g = A.Gasto(DB(config.DB_PATH), "medicion"); out = {}
for nombre, ref in et.items():
    img = (P / "fotos" / nombre).read_bytes()
    try:
        r = A.ver_foto(c, g, img)
    except Exception as e:
        out[nombre] = {"error": str(e)[:100]}; print(nombre, "ERROR", e, flush=True); continue
    vistos = {}
    for o in r["observaciones"]:
        if o["familia"] == O.OTRO or o["confianza"] < 0.5: continue
        vistos.setdefault(o["familia"], o)
    segunda = None; final = {}
    for fam, o in vistos.items():
        v, segunda = A.verificar_foto(c, g, img, fam, segunda=segunda)
        cant = None
        if v["presente"] and fam not in A.NO_CONTABLES_FAM:
            cant = A.contar_foto(c, g, img, fam)["cantidad"]
        final[fam] = {"nova": o["cantidad"], "confirmado": v["presente"], "qwen": cant}
    out[nombre] = {"escena": r["escena"], "final": final}
    print(nombre, final, flush=True)
(P / "resultado_medicion.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("USD", g.resumen()["usd"])
