import re

from app import catalogo as C

CAMPOS = ["id", "codigo", "nombre_tecnico", "nombre_comercial", "sinonimos_cl", "nombre_en", "categoria", "subcategoria",
          "unidad_inventario", "unidad_compra", "unidad_consumo", "caracteristicas_visuales", "geometria", "metodo_conteo",
          "atributos_no_visuales", "confusiones", "dificultad_visual", "mapeo_faena_mat", "prioritaria"]


def test_al_menos_100_clases_de_las_20_familias():
    assert len(C.CLASES) >= 100
    assert {c["familia_num"] for c in C.CLASES} == set(C.FAMILIAS)


def test_campos_completos_e_identificadores_unicos():
    for c in C.CLASES:
        for k in CAMPOS:
            assert k in c, (c["codigo"], k)
        assert c["nombre_tecnico"] and c["caracteristicas_visuales"] and c["metodo_conteo"]
        assert c["sinonimos_cl"], c["codigo"]
        assert c["dificultad_visual"] in ("baja", "media", "alta", "muy alta")
    assert len({c["id"] for c in C.CLASES}) == len(C.CLASES)
    assert len({c["codigo"] for c in C.CLASES}) == len(C.CLASES)


def test_mapeo_a_faena_mat_con_formato_valido():
    for c in C.CLASES:
        assert c["mapeo_faena_mat"] is None or all(re.fullmatch(r"MAT-\d{3}", m) for m in c["mapeo_faena_mat"])


def test_no_hay_especificaciones_inventadas_en_los_nombres():
    # diámetros, espesores y resistencias van como atributo no visual, nunca en el nombre de la clase
    patron = re.compile(r"\d+\s*(mm|cm|kg|\")|Ø|\bH-?\d{2}\b|A630", re.I)
    for c in C.CLASES:
        assert not patron.search(c["nombre_tecnico"]), c["nombre_tecnico"]


def test_grupo_prioritario_reducido():
    prio = [c["codigo"] for c in C.CLASES if c["prioritaria"]]
    assert 8 <= len(prio) <= 15
    assert {"MAD-TAB", "ACE-BCO", "CEM-SCE"} <= set(prio)


def test_api_clases(cliente):
    r = cliente.get("/api/v1/classes").json()
    assert r["total"] == len(C.CLASES)
    assert cliente.get("/api/v1/classes", params={"prioritaria": True}).json()["total"] == sum(c["prioritaria"] for c in C.CLASES)
    assert cliente.get("/api/v1/classes", params={"q": "volcanita"}).json()["clases"][0]["codigo"] == "PLA-YCS"
    assert cliente.get("/api/v1/classes/MAD-TAB").json()["id"] == "FDS-0001"
    assert cliente.get("/api/v1/classes/NO-EXISTE").status_code == 404
    assert cliente.get("/api/v1/classes", params={"formato": "csv"}).text.startswith("\ufeffid,codigo")


def test_exporta_json_csv_excel(tmp_path):
    import openpyxl
    r = C.exportar(tmp_path)
    assert all(p.exists() for p in r.values())
    wb = openpyxl.load_workbook(r["xlsx"])
    assert {"Clases", "Prioritarias", "Familias"} <= set(wb.sheetnames)
    assert wb["Clases"].max_row == len(C.CLASES) + 1
