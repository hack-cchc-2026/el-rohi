from app import config
from tests.utiles import png, subir, video


def test_importar_conserva_original_y_no_duplica(cliente):
    datos = png()
    r = subir(cliente, datos, empresa="Constructora X", obra="Obra 1")
    iid = r["importadas"][0]
    img = cliente.get(f"/api/v1/images/{iid}").json()
    assert (img["ancho"], img["alto"]) == (200, 100) and img["estado"] == "SIN_ETIQUETAR"
    assert (config.ORIGINALES / img["archivo"]).read_bytes() == datos        # copia byte a byte
    assert subir(cliente, datos)["repetidas"] == [iid]                       # misma foto → no se duplica
    assert cliente.get(f"/api/v1/images/{iid}/file").content == datos
    assert cliente.get("/api/v1/images", params={"obra": "Obra 1"}).json()["total"] == 1


def test_importar_carpeta_agrupa_por_subcarpeta(cliente, tmp_path):
    (tmp_path / "pila1").mkdir(); (tmp_path / "pila2").mkdir()
    (tmp_path / "pila1" / "a.png").write_bytes(png(ruido=1)); (tmp_path / "pila1" / "b.png").write_bytes(png(ruido=2))
    (tmp_path / "pila2" / "c.png").write_bytes(png(ruido=3)); (tmp_path / "nota.txt").write_text("x")
    r = cliente.post("/api/v1/images/import-folder", json={"carpeta": str(tmp_path), "usuario": "ana"}).json()
    assert len(r["importadas"]) == 3
    grupos = {i["grupo_escena"] for i in cliente.get("/api/v1/images").json()["imagenes"]}
    assert grupos == {"carpeta:pila1", "carpeta:pila2"}


def test_video_se_convierte_en_cuadros_del_mismo_grupo(cliente, tmp_path):
    ruta = tmp_path / "v.mp4"; video(ruta, segundos=4)
    r = cliente.post("/api/v1/images/import", files=[("archivos", ("v.mp4", ruta.read_bytes(), "video/mp4"))],
                     data={"usuario": "ana"}).json()
    assert len(r["importadas"]) == 4 and len(r["videos"]) == 1
    imgs = cliente.get("/api/v1/images").json()["imagenes"]
    assert len({i["grupo_escena"] for i in imgs}) == 1 and all(i["video_origen"] for i in imgs)


def _crear(cliente, iid, **kw):
    base = {"imagen_id": iid, "usuario": "ana", "clase_id": "MAD-TAB", "geometria": "bbox", "bbox": [10, 10, 50, 40]}
    return cliente.post("/api/v1/annotations", json={**base, **kw})


def test_anotaciones_validacion_edicion_y_eliminacion(cliente):
    iid = subir(cliente)["importadas"][0]
    a = _crear(cliente, iid).json()
    assert a["clase_id"] == "FDS-0001" and a["cantidad"] == 1 and a["clase_codigo"] == "MAD-TAB"
    assert cliente.get(f"/api/v1/images/{iid}").json()["estado"] == "EN_REVISION"
    assert _crear(cliente, iid, bbox=[150, 50, 250, 90]).status_code == 422          # fuera de la imagen
    assert _crear(cliente, iid, clase_id="NO-EXISTE").status_code == 422
    assert _crear(cliente, iid, geometria="poligono", poligono=[[0, 0], [10, 10], [20, 20]]).status_code == 422  # sin área
    p = _crear(cliente, iid, geometria="poligono", poligono=[[10, 10], [60, 10], [60, 50], [10, 50]]).json()
    assert p["bbox"] == [10, 10, 60, 50]
    pt = _crear(cliente, iid, geometria="punto", punto=[30, 30], tipo_objeto="cara_visible", oculto=True).json()
    assert pt["oculto"] == 1
    g = _crear(cliente, iid, tipo_objeto="pila", cantidad=None).json()
    assert g["cantidad_desconocida"] == 1 and g["cantidad"] is None
    e = cliente.put(f"/api/v1/annotations/{a['id']}", json={"usuario": "beto", "bbox": [12, 12, 52, 42], "truncado": True}).json()
    assert e["bbox"] == [12, 12, 52, 42] and e["truncado"] == 1 and e["modificado_por"] == "beto"
    cliente.delete(f"/api/v1/annotations/{a['id']}", params={"usuario": "ana"})
    assert len(cliente.get(f"/api/v1/images/{iid}/annotations").json()) == 3
    cliente.post(f"/api/v1/annotations/{a['id']}/restore", json={"usuario": "ana"})
    assert len(cliente.get(f"/api/v1/images/{iid}/annotations").json()) == 4
    assert _crear(cliente, iid, usuario="").status_code == 400                       # responsable obligatorio


def test_sesion_con_region_cuenta_solo_lo_de_adentro(cliente):
    iid = subir(cliente)["importadas"][0]
    s = cliente.post("/api/v1/sessions", json={"imagen_id": iid, "usuario": "ana", "clase_id": "MAD-TAB",
                                               "region": [0, 0, 100, 100]}).json()
    assert s["ciego"] == 1 and s["region"] == [0, 0, 100, 100]
    for x in (20, 40, 150):
        _crear(cliente, iid, geometria="punto", punto=[x, 50], sesion_id=s["id"])
    c = cliente.get(f"/api/v1/sessions/{s['id']}").json()["conteo_parcial"]
    assert c["unidades"] == 2
    assert cliente.post("/api/v1/sessions", json={"imagen_id": iid, "usuario": "ana", "clase_id": "MAD-TAB",
                                                  "region": [0, 0, 300, 100]}).status_code == 422
