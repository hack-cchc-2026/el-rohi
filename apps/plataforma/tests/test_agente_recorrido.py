"""Agente del recorrido: cálculos puros (obra_corinto) y ciclo del agente con un Bedrock falso (sin AWS ni costo)."""
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from faena import agente_recorrido as A, semilla
from faena import obra_corinto as O
from faena.db import DB


def test_todos_los_materiales_tienen_familia():
    assert all(O.familia_de(m["producto"]) for m in O.cargar()["materiales"])
    assert len(O.cargar()["materiales"]) == 41


def test_plan_semana_desde_la_gantt():
    p = O.plan("2027-02-17")                      # miércoles
    assert (p["desde"], p["hasta"]) == ("2027-02-15", "2027-02-21")
    items = {x["item"] for x in p["partidas"]}
    assert "2,6,2" in items                       # pernos de anclaje
    pernos = next(x for x in p["partidas"] if x["item"] == "2,6,2")["materiales"]
    assert {m["familia"] for m in pernos} == {"pernos_tuercas_golillas"}
    assert next(m for m in pernos if m["codigo"] == "M-028")["comprado"] == 650


def test_validar_descarta_lo_fuera_de_vocabulario():
    assert O.validar_observacion({"familia": "cemento_marca_x", "confianza": .9, "evidencia": "a"}) is None
    assert O.validar_observacion({"familia": "sacos", "confianza": 1.4, "evidencia": "a"}) is None
    assert O.validar_observacion({"familia": "sacos", "confianza": .9, "evidencia": ""}) is None
    o = O.validar_observacion({"familia": "sacos", "confianza": .9, "evidencia": "pallet", "cantidad": 0})
    assert o["cantidad"] is None                  # 0 = no se pudo contar


def _f(i, obs, verif=None):
    return {"indice": i, "segundo": i, "observaciones": [O.validar_observacion(o) for o in obs],
            "verificaciones": verif or {}}


def test_consolidar_no_suma_tomas_repetidas():
    fot = [_f(0, [{"familia": "ladrillo", "cantidad": 200, "confianza": .8, "evidencia": "pallet"}]),
           _f(1, [{"familia": "ladrillo", "cantidad": 350, "confianza": .9, "evidencia": "pallet"}]),
           _f(2, [{"familia": "ladrillo", "cantidad": 300, "confianza": .9, "evidencia": "pallet"}])]
    c = O.consolidar(fot)
    assert c["ladrillo"]["mejor"]["cantidad"] == 350 and c["ladrillo"]["mejor"]["indice"] == 1
    assert c["ladrillo"]["fotogramas"] == [0, 1, 2]


def test_consolidar_respeta_la_verificacion():
    fot = [_f(0, [{"familia": "tineta_pintura", "cantidad": 3, "confianza": .5, "evidencia": "baldes"}],
              {"tineta_pintura": {"presente": False, "confianza": .9}})]
    assert "tineta_pintura" not in O.consolidar(fot)


def test_informe_estados_y_cantidades():
    p = O.plan("2027-03-22")
    fams = {m["familia"] for x in p["partidas"] for m in x["materiales"]}
    assert "ladrillo" in fams
    cons = O.consolidar([_f(0, [{"familia": "ladrillo", "cantidad": 400, "confianza": .9, "evidencia": "pallet"},
                                {"familia": "plancha_yeso_fibrocemento", "cantidad": 10, "confianza": .9, "evidencia": "x"}])])
    inf = O.informe(p, cons)
    lad = next(f for f in inf["filas"] if f["codigo"] == "M-047")
    assert (lad["estado"], lad["contado"], lad["comprado"]) == ("Está", 400, 7488)
    assert all(f["estado"] == "No observado" for f in inf["filas"] if f["codigo"] != "M-047" and f["unidad"] != "M3"
               and O.familia_de(f["material"]) != "ladrillo")
    assert [x["familia"] for x in inf["no_planificado"]] == ["plancha_yeso_fibrocemento"]


def test_informe_no_cuenta_granel_ni_familias_compartidas():
    p = {"desde": "x", "hasta": "y", "partidas": [{"item": "1", "partida": "P", "materiales": [
        {"codigo": "A", "material": "PERNO 3/4", "familia": "pernos_tuercas_golillas", "unidad": "UNIDAD", "comprado": 10, "oc": []},
        {"codigo": "B", "material": "TUERCA 3/4", "familia": "pernos_tuercas_golillas", "unidad": "UNIDAD", "comprado": 10, "oc": []},
        {"codigo": "C", "material": "HORMIGON", "familia": "hormigon", "unidad": "M3", "comprado": 5, "oc": []}]}]}
    cons = O.consolidar([_f(0, [{"familia": "pernos_tuercas_golillas", "cantidad": 50, "confianza": .9, "evidencia": "caja"},
                                {"familia": "hormigon", "cantidad": 3, "confianza": .9, "evidencia": "mixer"},
                                ])])
    filas = {f["codigo"]: f for f in O.informe(p, cons)["filas"]}
    assert filas["A"]["estado"] == "Está · tipo por confirmar" and filas["A"]["contado"] is None
    assert filas["C"]["estado"] == "Está" and filas["C"]["contado"] is None


def test_informe_baja_confianza_queda_revisar():
    p = O.plan("2027-03-22")
    cons = O.consolidar([_f(0, [{"familia": "ladrillo", "cantidad": 40, "confianza": .5, "evidencia": "algo rojo"}])])
    lad = next(f for f in O.informe(p, cons)["filas"] if f["codigo"] == "M-047")
    assert lad["estado"] == "Revisar"


# ------------------------------------------------------------------------- ciclo del agente, Bedrock falso
class BedrockFalso:
    def __init__(self):
        self.llamadas = []
        self.guion = [("ver_plan", {"fecha": "2027-03-22"}), ("preparar_fotogramas", {"cada_segundos": 1}),
                      ("analizar_fotogramas", {"indices": [0, 1, 2]}),
                      ("verificar_material", {"indice": 1, "familia": "ladrillo"}), ("informe_final", {})]

    def converse(self, **kw):
        self.llamadas.append(kw)
        uso = {"inputTokens": 100, "outputTokens": 10}
        elegido = kw.get("toolConfig", {}).get("toolChoice", {}).get("tool", {}).get("name")
        if "qwen" in kw["modelId"]:     # segunda opinión ciega: modelo sin tool use, responde JSON en texto
            texto = json.dumps({"escena": "acopio", "materiales": [
                {"familia": "ladrillo", "cantidad": 150, "cantidad_aproximada": True, "confianza": .9, "evidencia": "pallet"}]})
            return {"output": {"message": {"role": "assistant", "content": [{"text": "```json\n" + texto + "\n```"}]}},
                    "usage": uso, "stopReason": "end_turn"}
        if elegido == "reportar_materiales":
            mats = [{"familia": "ladrillo", "cantidad": 120, "cantidad_aproximada": True, "confianza": .6,
                     "evidencia": "pallet de ladrillos"},
                    {"familia": "cemento_inventado", "cantidad": 3, "cantidad_aproximada": False, "confianza": .9,
                     "evidencia": "x"}]
            return self._tool(elegido, {"escena": "acopio", "materiales": mats}, uso)
        if self.guion:
            nombre, args = self.guion.pop(0)
            return {"output": {"message": {"role": "assistant", "content": [
                {"text": f"<thinking>uso {nombre}</thinking>"},
                {"toolUse": {"toolUseId": f"t{len(self.llamadas)}", "name": nombre, "input": args}}]}},
                "usage": uso, "stopReason": "tool_use"}
        return {"output": {"message": {"role": "assistant", "content": [{"text": "Ladrillo: está."}]}},
                "usage": uso, "stopReason": "end_turn"}

    @staticmethod
    def _tool(nombre, entrada, uso):
        return {"output": {"message": {"role": "assistant", "content": [
            {"toolUse": {"toolUseId": "v", "name": nombre, "input": entrada}}]}}, "usage": uso, "stopReason": "tool_use"}


def _db(tmp_path):
    d = DB(tmp_path / "t.db")
    semilla.cargar(d, entorno="operacion")
    return d


@pytest.fixture
def video(tmp_path):
    ruta = tmp_path / "v.mp4"
    out = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for k in range(30):
        out.write(np.full((240, 320, 3), k * 8, np.uint8))
    out.release()
    return ruta


def test_agente_completo_con_bedrock_falso(tmp_path, video, monkeypatch):
    monkeypatch.setattr(A, "CARPETA", tmp_path / "rec")
    db = _db(tmp_path)
    falso = BedrockFalso()
    rec = A.Recorrido(db, video, "2027-03-22", cliente=falso)
    A.correr_agente(rec)
    assert [p["herramienta"] for p in rec.pasos] == ["ver_plan", "preparar_fotogramas", "analizar_fotogramas",
                                                     "verificar_material", "informe_final"]
    assert all(p["estado"] == "ok" for p in rec.pasos)
    assert rec.explicacion == "Ladrillo: está."
    assert "<thinking>" not in rec.pasos[0]["justificacion"]
    lad = next(f for f in rec.resultado["filas"] if f["codigo"] == "M-047")
    # La foto 1 se verificó a ciegas (150 con confianza .9): gana esa vista; el material inventado se descartó.
    assert (lad["estado"], lad["contado"]) == ("Está", 135)     # mediana de 120 (visión) y 150 (segunda opinión)
    assert not any("inventado" in str(f) for f in rec.fotogramas)
    eventos = db.q("SELECT herramienta FROM eventos WHERE sesion=?", (rec.id,))
    assert len(eventos) == 5
    assert rec.gasto.resumen()["usd"] > 0


def test_tope_por_recorrido_detiene(tmp_path, video, monkeypatch):
    monkeypatch.setattr(A, "CARPETA", tmp_path / "rec")
    monkeypatch.setattr(A, "MAX_USD_RECORRIDO", 0.0)
    rec = A.Recorrido(_db(tmp_path), video, "2027-03-22", cliente=BedrockFalso())
    with pytest.raises(A.TopeAlcanzado):
        A.correr_agente(rec)


def test_segunda_opinion_ciega_descarta_lo_que_no_ve():
    class Falso:
        def converse(self, **kw):
            return {"output": {"message": {"content": [{"toolUse": {"toolUseId": "v", "name": "reportar_materiales",
                    "input": {"escena": "x", "materiales": [{"familia": "sacos", "cantidad": 20, "confianza": .9,
                                                              "evidencia": "pallet", "cantidad_aproximada": True}]}}}]}},
                    "usage": {"inputTokens": 1, "outputTokens": 1}}
    class G:
        def antes(self): pass
        def sumar(self, *a, **k): pass
    v, segunda = A.verificar_foto(Falso(), G(), b"jpg", "plancha_acero", modelo="us.amazon.nova-pro-v1:0")
    assert v["presente"] is False and v["cantidad"] is None
    v2, _ = A.verificar_foto(Falso(), G(), b"jpg", "sacos", segunda=segunda)   # reutiliza el análisis, sin otra llamada
    assert v2["presente"] and v2["cantidad"] == 20


def test_foto_que_falla_no_detiene_el_recorrido(tmp_path, video, monkeypatch):
    monkeypatch.setattr(A, "CARPETA", tmp_path / "rec")
    class Roto(BedrockFalso):
        def converse(self, **kw):
            if kw.get("toolConfig", {}).get("toolChoice"):
                raise RuntimeError("ModelErrorException")
            return super().converse(**kw)
    rec = A.Recorrido(_db(tmp_path), video, "2027-03-22", cliente=Roto())
    rec.ejecutar("preparar_fotogramas", {"cada_segundos": 1})
    r = rec.ejecutar("analizar_fotogramas", {"indices": [0, 1]})
    assert len(r["analizados"]) == 2 and all(f.get("error") for f in rec.fotogramas[:2])


def test_otro_material_sin_detalle_se_descarta():
    assert O.validar_observacion({"familia": "otro_material", "confianza": .9, "evidencia": "algo"}) is None
    assert O.validar_observacion({"familia": "otro_material", "confianza": .9, "evidencia": "x", "detalle": "andamio"})


def test_conteo_consenso_mediana_y_dudoso():
    assert O.conteo_consenso({"a": 12, "b": 30, "c": 1}) == {"cantidad": 12, "dudoso": True}
    assert O.conteo_consenso({"a": 8, "b": 8, "c": None}) == {"cantidad": 8, "dudoso": False}
    assert O.conteo_consenso({"a": None, "b": 0}) == {"cantidad": None, "dudoso": False}
    assert O.conteo_consenso({"a": 7, "b": None}) == {"cantidad": 7, "dudoso": True}     # un solo conteo
