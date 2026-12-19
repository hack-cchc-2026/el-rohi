"""Inventario por video: carteles → salas, conteo por sala y comparación entre dos videos (sin llamar a la IA real)."""
import re
import cv2
import numpy as np
import pytest

from faena import inventario_video as INV, semilla
from faena.db import DB


# ------------------------------------------------------------------ funciones puras
def test_sala_de_cartel_unifica_nombres():
    assert INV.sala_de_cartel("BAÑO") == "BAÑO"
    assert INV.sala_de_cartel("Baños Damas") == "BAÑO"
    assert INV.sala_de_cartel("SS.HH.") == INV.sala_de_cartel("SSHH") == "BAÑO"
    assert INV.sala_de_cartel("Sala de Descanso") == "SALA DE DESCANSO"
    assert INV.sala_de_cartel("sala de trabajo 2") == "SALA DE TRABAJO"
    assert INV.sala_de_cartel(None) is None and INV.sala_de_cartel("null") is None
    assert INV.sala_de_cartel("Zona Trabajo") == "SALA DE TRABAJO"
    assert INV.sala_de_cartel("BANOS") == "BAÑO"
    # logos, pendones y siglas no abren una sala falsa
    assert INV.sala_de_cartel("HACKING 2026") is None and INV.sala_de_cartel("chr") is None
    assert INV.sala_de_cartel("Bodega 3", extra=[]) is None
    assert INV.sala_de_cartel("Bodega 3", extra=["Bodega"]) == "BODEGA"


def test_un_logo_no_cambia_la_sala():
    assert INV.asignar_zonas(["Zona Trabajo", "chr", "HACKING 2026", "BANOS"]) == ["SALA DE TRABAJO"] * 3 + ["BAÑO"]


def test_asignar_zonas_usa_el_ultimo_cartel():
    z = INV.asignar_zonas([None, "Baño", None, None, "Sala de trabajo", None])
    assert z == [INV.SIN_ZONA, "BAÑO", "BAÑO", "BAÑO", "SALA DE TRABAJO", "SALA DE TRABAJO"]


def _inv(salas):
    return {"salas": {s: {"objetos": [{"tipo": t, "cantidad": q} for t, q in objs.items()]} for s, objs in salas.items()}}


def test_comparar_detecta_movido_disminuyo_nuevo_y_ya_no_esta():
    base = _inv({"SALA DE TRABAJO": {"sillas": 6, "mesa": 2, "impresora": 1},
                 "SALA DE DESCANSO": {"silla": 2, "microondas": 1}})
    nuevo = _inv({"SALA DE TRABAJO": {"silla": 4, "mesa": 1},
                  "SALA DE DESCANSO": {"sillas": 4, "microondas": 1, "planta": 1}})
    c = {(x["cambio"], x["tipo"].rstrip("s").lower()): x for x in INV.comparar(base, nuevo)}
    mov = c[("se_movio", "silla")]
    assert (mov["cantidad"], mov["desde"], mov["hacia"]) == (2, "SALA DE TRABAJO", "SALA DE DESCANSO")
    assert c[("disminuyo", "mesa")]["cantidad"] == 1
    assert c[("ya_no_esta", "impresora")]["cantidad"] == 1
    assert c[("nuevo", "planta")]["cantidad"] == 1
    assert ("sin_cambio", "microonda") in c


def test_comparar_ignora_salas_que_no_se_recorrieron():
    base = _inv({"BAÑO": {"espejo": 2}, "SALA DE TRABAJO": {"silla": 3}})
    nuevo = _inv({"SALA DE TRABAJO": {"silla": 3}})
    cambios = INV.comparar(base, nuevo)
    assert all(x["cambio"] == "sin_cambio" for x in cambios)          # el espejo no "desapareció": no se filmó el baño
    assert INV.salas_sin_comparar(base, nuevo) == {"solo_en_base": ["BAÑO"], "solo_en_nuevo": []}


def test_movido_y_ademas_disminuyo():
    base = _inv({"A": {"silla": 5}, "B": {"silla": 0}})
    nuevo = _inv({"A": {"silla": 1}, "B": {"silla": 2}})
    c = INV.comparar(base, nuevo)
    assert [(x["cambio"], x["cantidad"]) for x in c] == [("disminuyo", 2), ("se_movio", 2)]


# ------------------------------------------------------------------ análisis completo con una IA falsa
class MotorFalso:
    nombre, modelo = "falso", "amazon.nova-lite-v1:0"

    def __init__(self):
        self.llamadas = []

    def consultar(self, imagenes, texto, max_tokens=2000):
        self.llamadas.append((len(imagenes), texto[:40]))
        uso = {"input_tokens": 1000 * len(imagenes), "output_tokens": 100}
        if "cartel" in texto and "Para CADA foto" in texto:
            # el video de prueba muestra el cartel del baño en la foto 1 y el de la sala de trabajo en la foto 6
            n0 = sum(n for n, t in self.llamadas[:-1] if "Para CADA" in t)
            fotos = [{"i": i, "cartel": {1: "Baño", 6: "Sala de trabajo"}.get(n0 + i)} for i in range(len(imagenes))]
            return {"fotos": fotos, "_uso": uso}
        if "verificacion" in texto:     # segunda pasada: confirma todo lo contado
            tipos = re.findall(r"(\w+) \(fotos", texto)
            return {"verificacion": [{"tipo": t, "visible": "si"} for t in tipos], "_uso": uso}
        if '"BAÑO"' in texto:
            return {"sala": "BAÑO", "objetos": [{"tipo": "lavamanos", "cantidad": 2, "confianza": "alta", "fotos": [0]}], "_uso": uso}
        return {"sala": "SALA DE TRABAJO", "objetos": [{"tipo": "silla", "cantidad": 4, "confianza": "media", "fotos": [0, 1]}], "_uso": uso}


@pytest.fixture()
def entorno(tmp_path, monkeypatch):
    monkeypatch.setattr(INV, "CARPETA", tmp_path / "inventarios")
    d = DB(tmp_path / "f.db")
    semilla.cargar(d, entorno="operacion")
    ruta = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), 10, (320, 240))
    for k in range(120):                      # 12 s
        img = np.full((240, 320, 3), (k * 2) % 255, np.uint8)
        w.write(img)
    w.release()
    return d, ruta


def test_analizar_video_cuenta_por_sala_y_registra_gasto(entorno):
    d, ruta = entorno
    motor = MotorFalso()
    inv = INV.analizar(d, motor, ruta, "Video 1")
    assert inv["fotos_video"] == 12
    assert set(inv["salas"]) == {"BAÑO", "SALA DE TRABAJO"}
    assert inv["salas"]["BAÑO"]["objetos"][0]["cantidad"] == 2
    assert inv["sin_sala_seg"] == [0.0]                        # antes del primer cartel
    assert inv["gasto"]["llamadas"] == 2 + 2 + 2                 # 2 tandas de carteles + 2 salas + 2 verificaciones
    assert inv["gasto"]["usd"] > 0
    assert d.uno("SELECT COUNT(*) n FROM uso_ia WHERE origen='inventario'")["n"] == 1
    assert INV.cargar(inv["id"])["nombre"] == "Video 1"


def test_primer_video_base_y_segundo_comparado(entorno):
    d, ruta = entorno
    a = INV.analizar(d, MotorFalso(), ruta, "antes")
    INV.marcar_base(a["id"])
    b = INV.analizar(d, MotorFalso(), ruta, "después")
    r = INV.con_comparacion(b)
    assert r["comparacion"]["base"]["id"] == a["id"]
    assert all(x["cambio"] == "sin_cambio" for x in r["comparacion"]["cambios"])
    assert [i["id"] for i in INV.listar() if i["es_base"]] == [a["id"]]


def test_video_largo_sin_limite_reparte_fotos(tmp_path):
    ruta = tmp_path / "largo.mp4"
    w = cv2.VideoWriter(str(ruta), cv2.VideoWriter_fourcc(*"mp4v"), 5, (160, 120))
    for _ in range(5 * 60):                   # 60 s: antes se rechazaba (máx. 20 s)
        w.write(np.zeros((120, 160, 3), np.uint8))
    w.release()
    fotos, duracion, tiempos = INV.extraer_fotos(ruta, max_fotos=20)
    assert len(fotos) <= 20 and len(fotos) == len(tiempos)
    assert 55 <= duracion <= 61
    assert tiempos[0] == 0.0 and tiempos[-1] > 50


def test_paso_muestreo():
    assert INV.paso_muestreo(30, 600, max_fotos=120) == 30        # 20 s → 1 foto por segundo
    assert INV.paso_muestreo(30, 18000, max_fotos=120) == 150     # 10 min → 120 fotos repartidas



class MotorQueSeCorta(MotorFalso):
    """Simula Bedrock: la primera lectura de carteles con 10 fotos se corta (max_tokens); después responde."""

    def consultar(self, imagenes, texto, max_tokens=2000):
        if "Para CADA foto" in texto:
            primera = not any("Para CADA" in t for _, t in self.llamadas)
            self.llamadas.append((len(imagenes), texto[:40]))
            if primera and len(imagenes) == 10:
                raise ValueError("Respuesta incompleta de Bedrock (max_tokens)")
            return {"fotos": [{"i": 0, "cartel": "null"}, {"i": 1, "cartel": "HACKING 2026"}], "_uso": {}}
        return super().consultar(imagenes, texto, max_tokens)


def test_respuesta_cortada_reintenta_y_no_bota_el_video(entorno):
    db, ruta = entorno
    inv = INV.analizar(db, MotorQueSeCorta(), ruta, "cortado")
    assert inv["fotos_sin_leer_seg"] == []
    assert inv["salas"] == {} and inv["carteles"] == []          # «null» y el pendón no son salas
    assert inv["letreros_ignorados"]


def test_renombrar_eliminar_y_restaurar(entorno, monkeypatch, tmp_path):
    monkeypatch.setattr(INV, "PAPELERA", tmp_path / "papelera")
    d, ruta = entorno
    a = INV.marcar_base(INV.analizar(d, MotorFalso(), ruta, "Video 1")["id"])
    b = INV.analizar(d, MotorFalso(), ruta, "Video 2")
    assert INV.renombrar(b["id"], "  Después  ")["nombre"] == "Después"
    with pytest.raises(ValueError):
        INV.renombrar(b["id"], "   ")
    INV.eliminar(a["id"])                                       # se borra la base
    assert [i["id"] for i in INV.listar()] == [b["id"]] and INV.base_actual() is None
    papelera = INV.listar_papelera()
    assert [p["id"] for p in papelera] == [a["id"]]
    INV.restaurar(papelera[0]["pid"])                          # vuelve a la lista, y sigue siendo la base
    assert INV.base_actual()["id"] == a["id"] and INV.listar_papelera() == []
    assert INV.eliminar_todos() == 2 and INV.listar() == [] and len(INV.listar_papelera()) == 2
    with pytest.raises(ValueError):
        INV.eliminar("../datos")


def test_csv_y_video_guardado(entorno):
    d, ruta = entorno
    inv = INV.analizar(d, MotorFalso(), ruta, "Video 1")
    texto = INV.a_csv(inv)
    assert texto.startswith("\ufeffsala,objeto,cantidad,ubicacion,confianza")
    assert "BAÑO,lavamanos,2" in texto
    assert INV.video_de(inv["id"]) is None                     # analizar() no copia el video; lo guarda app.py
    (INV.CARPETA / inv["id"] / "video.mp4").write_bytes(b"x")
    assert INV.video_de(inv["id"]).name == "video.mp4"
