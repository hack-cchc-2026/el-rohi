"""Importación de predicciones, alcance espacial, conteo ciego, conteos humanos, validación y comparación."""
import json

from tests.utiles import png, subir

SAM = [{"score": 0.9, "p": [[10, 10], [30, 10], [30, 40], [10, 40]]},       # tabla 1 (relativa al recorte)
       {"score": 0.8, "p": [[40, 10], [90, 10], [90, 40], [40, 40]]},       # fusiona tablas 2 y 3
       {"score": 0.7, "p": [[5, 60], [15, 60], [15, 70], [5, 70]]}]         # falso positivo
REGION = [100, 50, 200, 150]
NOVA = {"output": {"message": {"role": "assistant", "content": [{"text": "```json\n" + json.dumps(
    {"materiales": [{"nombre": "Madera", "cantidad_visible": 10, "unidad": "pieza"}]}) + "\n```"}]}}, "usage": {"totalTokens": 5}}
DINO = {"dimensiones": [320, 200], "detecciones": [{"clase": "Tablas", "puntaje": 0.33, "caja": [90, 40, 210, 160]}]}


def _imp(c, iid, obj, nombre, modelo, **extra):
    return c.post("/api/v1/predictions/import", files={"archivo": (nombre, json.dumps(obj).encode(), "application/json")},
                  data={"imagen_id": iid, "modelo": modelo, "version": "t", "usuario": "ana", **extra})


def _preparar(c):
    iid = subir(c, png(320, 200), "obra.png")["importadas"][0]
    s = c.post("/api/v1/sessions", json={"imagen_id": iid, "usuario": "ana", "clase_id": "MAD-TAB", "region": REGION}).json()
    for x in (120, 150, 175):        # centros de 3 tablas (coordenadas de la foto completa)
        r = c.post("/api/v1/annotations", json={"imagen_id": iid, "usuario": "ana", "clase_id": "MAD-TAB", "geometria": "punto",
                                                "punto": [x, 75], "sesion_id": s["id"]})
        assert r.status_code == 200, r.text
    return iid, s


def test_sam_relativo_al_recorte_se_traslada_y_exige_region(cliente):
    iid = subir(cliente, png(320, 200), "obra.png")["importadas"][0]
    r = _imp(cliente, iid, SAM, "segmentos.json", "SAM")
    assert r.status_code == 422 and "recorte" in r.json()["detail"]
    r = _imp(cliente, iid, SAM, "segmentos.json", "SAM", region="100,50,200,150", clase_por_defecto="MAD-TAB")
    assert r.status_code == 200 and r.json()["predicciones"] == 3
    p = cliente.get(f"/api/v1/images/{iid}/predictions").json()["predicciones"][0]
    assert p["poligono"][0] == [110.0, 60.0] and p["bbox"] == [110.0, 60.0, 130.0, 90.0]
    assert _imp(cliente, iid, SAM, "otra-vez.json", "SAM", region="100,50,200,150").json()["repetido"] is True


def test_dino_valida_dimensiones(cliente):
    iid = subir(cliente, png(320, 200), "obra.png")["importadas"][0]
    malo = {**DINO, "dimensiones": [740, 416]}
    assert _imp(cliente, iid, malo, "d.json", "DINO").status_code == 422
    assert _imp(cliente, iid, DINO, "d.json", "DINO").status_code == 200


def test_conteo_ciego_oculta_predicciones_y_registra_si_se_miran(cliente):
    iid, s = _preparar(cliente)
    _imp(cliente, iid, NOVA, "nova.json", "Nova Lite")
    assert cliente.get(f"/api/v1/images/{iid}/predictions?usuario=ana").json()["ocultas"] is True
    assert cliente.get(f"/api/v1/images/{iid}/predictions?usuario=otro").json()["ocultas"] is False
    assert cliente.get(f"/api/v1/images/{iid}/compare?lote=x&usuario=ana").status_code == 409
    assert cliente.get(f"/api/v1/images/{iid}/predictions?usuario=ana&ver=true").json()["ocultas"] is False
    assert cliente.get(f"/api/v1/sessions/{s['id']}").json()["predicciones_vistas"] == 1
    r = cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3}).json()
    assert r["conteo"]["ciego"] == 0


def test_segundo_contador_ciego_no_ve_marcas_del_primero(cliente):
    iid, s = _preparar(cliente)
    cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3})
    cliente.post("/api/v1/sessions", json={"imagen_id": iid, "usuario": "beto", "clase_id": "MAD-TAB", "region": REGION})
    d = cliente.get(f"/api/v1/images/{iid}?usuario=beto").json()
    assert d["ciego_activo"] and d["anotaciones"] == []
    assert cliente.get(f"/api/v1/images/{iid}/counts?usuario=beto").json()["conteos"] == []


def test_comparacion_sam_fusion_fp_y_omitido(cliente):
    iid, s = _preparar(cliente)
    r = cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3}).json()
    assert r["conteo"]["ciego"] == 1 and r["aviso"] is None
    lote = _imp(cliente, iid, SAM, "s.json", "SAM", region="100,50,200,150", clase_por_defecto="MAD-TAB").json()["lote"]["id"]
    c = cliente.get(f"/api/v1/images/{iid}/compare?lote={lote}&usuario=ana").json()
    assert c["estado"] == "evaluado" and c["tipo_referencia"] == "centros"
    m = c["metricas"]
    assert (m["tp"], m["fp"], m["fn"]) == (2, 1, 1)          # 1 fusionada empareja solo una de sus 2 tablas
    assert len(c["fusionadas"]) == 1 and len(c["fusionadas"][0]["objetos_humanos"]) == 2
    assert c["conteo"] == {**c["conteo"], "prediccion": 3, "referencia": 3, "error": 0}
    assert m["iou_medio_emparejados"] is None                # con centros no hay IoU


def test_nova_foto_completa_no_comparable_con_recorte(cliente):
    iid, s = _preparar(cliente)
    cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3})
    lote = _imp(cliente, iid, NOVA, "nova.json", "Nova Lite").json()["lote"]["id"]
    c = cliente.get(f"/api/v1/images/{iid}/compare?lote={lote}").json()
    assert c["estado"] == "no_comparable" and c["prediccion_cantidad"] == 10 and "conteo" not in c


def test_dino_es_grupo_no_unidades(cliente):
    iid, s = _preparar(cliente)
    cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3})
    lote = _imp(cliente, iid, DINO, "d.json", "DINO").json()["lote"]["id"]
    c = cliente.get(f"/api/v1/images/{iid}/compare?lote={lote}").json()
    assert c["estado"] == "evaluado_como_grupo" and c["cobertura"]["cubiertos_por_alguna_caja"] == 3 and "metricas" not in c


def test_sin_conteo_humano_no_hay_metricas_ni_validacion(cliente):
    iid = subir(cliente, png(320, 200), "obra.png")["importadas"][0]
    lote = _imp(cliente, iid, NOVA, "nova.json", "Nova Lite").json()["lote"]["id"]
    assert cliente.get(f"/api/v1/images/{iid}/compare?lote={lote}").json()["estado"] == "sin_referencia"
    r = cliente.post(f"/api/v1/images/{iid}/review", json={"revisor": "jefe", "estado": "VALIDADO"})
    assert r.status_code == 422 and "conteo humano" in r.json()["detail"]


def test_validacion_por_otro_revisor_y_discrepancias(cliente):
    iid, s = _preparar(cliente)
    cliente.post("/api/v1/counts", json={"sesion_id": s["id"], "usuario": "ana", "cantidad_visible_confirmada": 3})
    assert cliente.get(f"/api/v1/images/{iid}").json()["estado"] == "ETIQUETADO"
    assert cliente.post(f"/api/v1/images/{iid}/review", json={"revisor": "ana", "estado": "VALIDADO"}).status_code == 422
    s2 = cliente.post("/api/v1/sessions", json={"imagen_id": iid, "usuario": "beto", "clase_id": "MAD-TAB", "region": REGION}).json()
    cliente.post("/api/v1/counts", json={"sesion_id": s2["id"], "usuario": "beto", "cantidad_visible_confirmada": 4})
    assert cliente.get(f"/api/v1/images/{iid}").json()["estado"] == "REQUIERE_SEGUNDA_REVISION"
    assert cliente.post(f"/api/v1/images/{iid}/review", json={"revisor": "jefe", "estado": "VALIDADO"}).status_code == 422
    malo = cliente.get(f"/api/v1/images/{iid}/counts").json()["conteos"][1]["id"]
    cliente.post(f"/api/v1/counts/{malo}/reject", json={"revisor": "jefe", "motivo": "contó una tabla fuera de la región"})
    r = cliente.post(f"/api/v1/images/{iid}/review", json={"revisor": "jefe", "estado": "VALIDADO"})
    assert r.status_code == 200 and r.json()["estado"] == "VALIDADO"
