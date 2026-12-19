#!/usr/bin/env python3
"""
FAENA AI · Recorrido inteligente (versión de bajo costo, sin GPU)

Flujo:
  video del casco/celular
    -> se toma 1 cuadro cada N segundos (se descartan los borrosos y los repetidos)
    -> cada cuadro se asigna a una ZONA leyendo carteles QR pegados en la obra (OpenCV, gratis)
    -> por cada zona se envían pocos cuadros a un modelo de visión, que devuelve un inventario
       en JSON (sin contar dos veces el mismo objeto)
    -> el inventario se cruza con lo que el sistema dice que debería haber (reglas fijas en Python)
    -> salida: resultado.json (para el agente FAENA) + reporte.md + fotos de evidencia

Proveedores de visión:
  --proveedor mock       -> sin internet ni costo, usa respuestas de ejemplo (modo demo, rotulado)
  --proveedor anthropic  -> API real; requiere la variable ANTHROPIC_API_KEY
  --proveedor bedrock    -> Amazon Bedrock (Nova Lite por defecto); credenciales AWS de la cadena normal de boto3

Uso:
  python recorrido.py --video recorrido.mp4 --esperado esperado_demo.json --proveedor mock --salida salida/
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import cv2
import numpy as np

PREFIJO_QR = "FAENA:ZONA:"
ZONA_SIN_QR = "SIN_ZONA"

CATALOGO_OBJETOS = [
    "saco de cemento", "pallet de sacos de cemento", "fierro / barras de acero", "malla acma",
    "plancha OSB", "plancha de yeso-cartón", "perfil Metalcon", "pino dimensionado / madera",
    "moldaje", "alzaprima / puntal", "andamio", "betonera", "generador", "placa compactadora",
    "vibrador de inmersión", "contenedor", "baño químico", "áridos (arena / gravilla) en acopio",
    "ladrillos", "tubería", "carretilla",
]


# ----------------------------------------------------------------------------------------------
# 1. Extracción de cuadros + zona por QR
# ----------------------------------------------------------------------------------------------
@dataclass
class Cuadro:
    indice: int
    segundo: float
    zona: str
    imagen: np.ndarray = field(repr=False)


def nitidez(img: np.ndarray) -> float:
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def miniatura(img: np.ndarray) -> np.ndarray:
    return cv2.resize(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA)


def leer_qr(detector: cv2.QRCodeDetector, img: np.ndarray) -> str | None:
    texto, _, _ = detector.detectAndDecode(img)
    if texto and texto.startswith(PREFIJO_QR):
        return texto[len(PREFIJO_QR):].strip().upper()
    return None


def extraer_cuadros(video: Path, cada_seg: float, min_nitidez: float, umbral_repetido: float) -> list[Cuadro]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        sys.exit(f"No se pudo abrir el video: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    paso_qr = max(1, int(round(fps / 4)))          # el QR se busca ~4 veces por segundo
    paso_muestra = max(1, int(round(fps * cada_seg)))
    detector = cv2.QRCodeDetector()

    cuadros: list[Cuadro] = []
    zona_actual = ZONA_SIN_QR
    ultima_mini = None
    i = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if i % paso_qr == 0:
            zona = leer_qr(detector, img)
            if zona:
                zona_actual = zona
        if i % paso_muestra == 0 and nitidez(img) >= min_nitidez:
            mini = miniatura(img)
            repetido = ultima_mini is not None and float(np.mean(cv2.absdiff(mini, ultima_mini))) < umbral_repetido
            if not repetido:
                cuadros.append(Cuadro(i, i / fps, zona_actual, img))
                ultima_mini = mini
        i += 1
    cap.release()
    return cuadros


def agrupar_por_zona(cuadros: list[Cuadro], max_por_zona: int) -> dict[str, list[Cuadro]]:
    grupos: dict[str, list[Cuadro]] = {}
    for c in cuadros:
        grupos.setdefault(c.zona, []).append(c)
    for zona, lista in grupos.items():
        if len(lista) > max_por_zona:  # se eligen cuadros repartidos a lo largo del tramo
            idx = np.linspace(0, len(lista) - 1, max_por_zona).round().astype(int)
            grupos[zona] = [lista[k] for k in sorted(set(idx))]
    return grupos


# ----------------------------------------------------------------------------------------------
# 2. Modelo de visión (intercambiable)
# ----------------------------------------------------------------------------------------------
PROMPT_VISION = """Eres el módulo de visión de FAENA AI, un agente de abastecimiento para obras de construcción en Chile.
Recibes {n} fotos tomadas en orden durante un recorrido por la zona "{zona}" de la obra.
El MISMO objeto puede aparecer en varias fotos: cuéntalo UNA sola vez.

Identifica materiales y equipos. Usa preferentemente estos nombres: {catalogo}.
Si ves algo relevante que no está en la lista, usa un nombre corto y claro.

Reglas:
- No inventes. Si no estás seguro de qué es, usa tipo "no_identificado" y descríbelo.
- La cantidad es una ESTIMACIÓN: entrega minimo y maximo. Para objetos apilados, estima por el tamaño del montón.
- estado: "en_uso" | "sin_uso_aparente" | "a_la_intemperie" | "danado" | "no_determinable".
- confianza: "alta" | "media" | "baja".
- fotos: índices (desde 0) de las fotos donde aparece.

Responde SOLO con JSON válido, sin texto adicional:
{{"zona": "{zona}", "objetos": [{{"tipo": "...", "cantidad_min": 0, "cantidad_max": 0, "estado": "...", "confianza": "...", "fotos": [0], "observacion": "..."}}]}}"""


def a_jpeg_b64(img: np.ndarray, lado_max: int) -> str:
    h, w = img.shape[:2]
    escala = min(1.0, lado_max / max(h, w))
    if escala < 1.0:
        img = cv2.resize(img, (int(w * escala), int(h * escala)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return base64.b64encode(buf.tobytes()).decode()


def tokens_estimados(img: np.ndarray, lado_max: int) -> int:
    h, w = img.shape[:2]
    escala = min(1.0, lado_max / max(h, w))
    return int((w * escala) * (h * escala) / 750)  # aproximación usada por la API de Anthropic


def extraer_json(texto: str) -> dict:
    m = re.search(r"\{.*\}", texto, re.S)
    if not m:
        raise ValueError("El modelo no devolvió JSON")
    return json.loads(m.group(0))


class VisionMock:
    """Modo demo sin internet ni costo. Devuelve respuestas de ejemplo por zona."""
    nombre = "mock (MODO DEMO – respuestas de ejemplo, sin IA)"
    modelo = "mock"

    def __init__(self, archivo: Path):
        self.respuestas = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}

    def analizar(self, zona: str, cuadros: list[Cuadro]) -> dict:
        return self.respuestas.get(zona, {"zona": zona, "objetos": []})


class VisionAnthropic:
    def __init__(self, modelo: str, lado_max: int):
        import requests  # solo se necesita en modo real
        self.requests = requests
        self.clave = os.environ.get("ANTHROPIC_API_KEY")
        if not self.clave:
            sys.exit("Falta la variable de entorno ANTHROPIC_API_KEY (o usa --proveedor mock).")
        self.modelo = modelo
        self.lado_max = lado_max
        self.nombre = f"anthropic:{modelo}"

    def analizar(self, zona: str, cuadros: list[Cuadro]) -> dict:
        return self.consultar([c.imagen for c in cuadros], PROMPT_VISION.format(
            n=len(cuadros), zona=zona, catalogo=", ".join(CATALOGO_OBJETOS)))

    def consultar(self, imagenes: list[np.ndarray], texto: str, max_tokens: int = 2000) -> dict:
        """Envía fotos + instrucción y devuelve el JSON de la respuesta, con el uso real en "_uso"."""
        contenido = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                          "data": a_jpeg_b64(img, self.lado_max)}}
            for img in imagenes
        ]
        contenido.append({"type": "text", "text": texto})
        r = self.requests.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self.clave, "anthropic-version": "2023-06-01",
                     "content-type": "application/json"},
            json={"model": self.modelo, "max_tokens": max_tokens,
                  "messages": [{"role": "user", "content": contenido}]},
            timeout=120,
        )
        r.raise_for_status()
        datos = r.json()
        texto = "".join(b.get("text", "") for b in datos.get("content", []))
        resultado = extraer_json(texto)
        resultado["_uso"] = datos.get("usage", {})   # tokens reales cobrados (para controlar el gasto)
        return resultado


class VisionBedrock:
    """Visión con Amazon Bedrock (Converse API): mismo prompt y mismo JSON que VisionAnthropic.

    Las fotos se envían como bytes JPEG (no pasan por S3). Credenciales: las claves AWS del .env o, si faltan,
    la cadena normal de boto3 (AWS_PROFILE=faena, rol de la instancia, etc.). Nunca se escriben en el código.
    """

    def __init__(self, modelo: str, lado_max: int, region: str = "us-east-2",
                 clave_id: str = "", clave_secreta: str = "", cliente=None):
        self.modelo = modelo
        self.lado_max = lado_max
        self.nombre = f"bedrock:{modelo}"
        if cliente is None:
            import boto3  # solo se necesita con Bedrock activado
            extra = {"aws_access_key_id": clave_id, "aws_secret_access_key": clave_secreta} if clave_id and clave_secreta else {}
            cliente = boto3.client("bedrock-runtime", region_name=region, **extra)
        self.cliente = cliente

    def analizar(self, zona: str, cuadros: list[Cuadro]) -> dict:
        return self.consultar([c.imagen for c in cuadros], PROMPT_VISION.format(
            n=len(cuadros), zona=zona, catalogo=", ".join(CATALOGO_OBJETOS)))

    def consultar(self, imagenes: list[np.ndarray], texto: str, max_tokens: int = 2000) -> dict:
        """Envía fotos + instrucción y devuelve el JSON de la respuesta, con el uso real en "_uso"."""
        contenido = [{"image": {"format": "jpeg", "source": {"bytes": base64.b64decode(a_jpeg_b64(img, self.lado_max))}}}
                     for img in imagenes]
        contenido.append({"text": texto})
        datos = self.cliente.converse(
            modelId=self.modelo,
            messages=[{"role": "user", "content": contenido}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
        )
        if datos.get("stopReason") not in ("end_turn", "stop_sequence"):
            raise ValueError(f"Respuesta incompleta de Bedrock ({datos.get('stopReason')})")
        texto = "".join(b.get("text", "") for b in datos["output"]["message"]["content"])
        resultado = extraer_json(texto)
        uso = datos.get("usage", {})
        # Mismo formato de uso que la API de Anthropic, para el control de gasto (uso_ia).
        resultado["_uso"] = {"input_tokens": uso.get("inputTokens", 0), "output_tokens": uso.get("outputTokens", 0)}
        return resultado


# ----------------------------------------------------------------------------------------------
# 3. Cruce con lo esperado (reglas determinísticas: el modelo NO calcula)
# ----------------------------------------------------------------------------------------------
def normalizar(t: str) -> str:
    t = t.lower().strip()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        t = t.replace(a, b)
    return t


def coincide(tipo_visto: str, tipo_esperado: str) -> bool:
    a, b = normalizar(tipo_visto), normalizar(tipo_esperado)
    return a == b or a in b or b in a


def clp(x: float) -> str:
    return "$" + f"{int(round(x)):,}".replace(",", ".")


def cruzar(inventario: dict[str, dict], esperado: dict, hoy: date, tolerancia: float) -> list[dict]:
    alertas: list[dict] = []
    zonas_recorridas = set(inventario)
    partidas = {p["codigo"]: p for p in esperado.get("partidas", [])}

    # a) Equipos arrendados
    for eq in esperado.get("arriendos", []):
        zona = eq["zona"].upper()
        if zona not in zonas_recorridas:
            continue
        vistos = [o for o in inventario[zona].get("objetos", []) if coincide(o["tipo"], eq["tipo"])]
        partida = partidas.get(eq.get("partida", ""), {})
        if not vistos:
            alertas.append({
                "severidad": "Alta", "tipo": "equipo_arrendado_no_encontrado", "zona": zona,
                "detalle": f"{eq['cantidad']:g} × {eq['tipo']} (arriendo {eq['id']}, {eq['proveedor']}) deberían estar "
                           f"en {zona} y no aparecen en el recorrido.",
                "accion_sugerida": "Confirmar ubicación con bodega; si no está, revisar guía de retiro con el arrendador.",
                "fotos": [],
            })
            continue
        if partida.get("estado") == "terminada" and partida.get("fecha_termino"):
            dias = (hoy - date.fromisoformat(partida["fecha_termino"])).days
            if dias > esperado.get("politica", {}).get("dias_gracia_arriendo", 2):
                costo = dias * eq["tarifa_diaria"] * eq["cantidad"]
                alertas.append({
                    "severidad": "Crítica" if costo >= 500_000 else "Alta",
                    "tipo": "equipo_arrendado_ocioso", "zona": zona,
                    "detalle": f"{eq['cantidad']:g} × {eq['tipo']} siguen en {zona}. La partida "
                               f"{partida['codigo']} ({partida['nombre']}) terminó hace {dias} días. "
                               f"Costo de arriendo sin uso a la fecha: {clp(costo)} "
                               f"({clp(eq['tarifa_diaria'])}/día por unidad).",
                    "accion_sugerida": f"Solicitar retiro a {eq['proveedor']} (dentro de política) y verificar la "
                                       f"factura contra la guía de retiro.",
                    "costo_estimado_clp": costo,
                    "fotos": sorted({f for o in vistos for f in o.get("fotos", [])}),
                })

    # b) Materiales: diferencias de stock e intemperie
    for mat in esperado.get("stock_por_zona", []):
        zona = mat["zona"].upper()
        if zona not in zonas_recorridas:
            continue
        vistos = [o for o in inventario[zona].get("objetos", []) if coincide(o["tipo"], mat["tipo"])]
        cmin = sum(o.get("cantidad_min", 0) for o in vistos)
        cmax = sum(o.get("cantidad_max", 0) for o in vistos)
        sistema = mat["cantidad_sistema"]
        confiable = any(o.get("confianza") in ("alta", "media") for o in vistos) or not vistos
        if confiable and (cmax < sistema * (1 - tolerancia) or cmin > sistema * (1 + tolerancia)):
            alertas.append({
                "severidad": "Alta", "tipo": "diferencia_stock", "zona": zona,
                "detalle": f"{mat['tipo']}: el sistema registra {sistema:g} {mat['unidad']}; en el video se estiman "
                           f"entre {cmin} y {cmax}.",
                "accion_sugerida": "Programar conteo ciego de este material (sin mostrar la cantidad esperada).",
                "fotos": sorted({f for o in vistos for f in o.get("fotos", [])}),
            })

    for zona, inv in inventario.items():
        for o in inv.get("objetos", []):
            if o.get("estado") == "a_la_intemperie":
                alertas.append({
                    "severidad": "Media", "tipo": "material_a_la_intemperie", "zona": zona,
                    "detalle": f"{o['tipo']} a la intemperie en {zona}. {o.get('observacion', '')}".strip(),
                    "accion_sugerida": "Cubrir o trasladar a bodega; revisar pronóstico de lluvia.",
                    "fotos": o.get("fotos", []),
                })
            if o.get("estado") == "danado":
                alertas.append({
                    "severidad": "Media", "tipo": "material_danado", "zona": zona,
                    "detalle": f"{o['tipo']} con posible daño en {zona}. {o.get('observacion', '')}".strip(),
                    "accion_sugerida": "Verificar en terreno; si es de recepción reciente, reclamar al proveedor.",
                    "fotos": o.get("fotos", []),
                })

    orden = {"Crítica": 0, "Alta": 1, "Media": 2, "Baja": 3}
    return sorted(alertas, key=lambda a: orden.get(a["severidad"], 9))


# ----------------------------------------------------------------------------------------------
# 4. Salidas
# ----------------------------------------------------------------------------------------------
def guardar_evidencias(grupos: dict[str, list[Cuadro]], salida: Path) -> dict[str, list[str]]:
    rutas: dict[str, list[str]] = {}
    carpeta = salida / "evidencias"
    carpeta.mkdir(parents=True, exist_ok=True)
    for zona, lista in grupos.items():
        rutas[zona] = []
        for k, c in enumerate(lista):
            nombre = f"{zona}_{k:02d}_t{c.segundo:06.1f}s.jpg"
            cv2.imwrite(str(carpeta / nombre), c.imagen, [cv2.IMWRITE_JPEG_QUALITY, 80])
            rutas[zona].append(f"evidencias/{nombre}")
    return rutas


def escribir_reporte(resultado: dict, salida: Path) -> None:
    l = [f"# Recorrido inteligente – {resultado['obra']}", "",
         f"- Fecha de análisis: {resultado['fecha_analisis']}",
         f"- Video: {resultado['video']}",
         f"- Motor de visión: **{resultado['motor_vision']}**",
         f"- Cuadros analizados: {resultado['cuadros_analizados']} · Tokens de imagen estimados: "
         f"{resultado['tokens_imagen_estimados']:,}".replace(",", "."), ""]
    costo = sum(a.get("costo_estimado_clp", 0) for a in resultado["alertas"])
    l += [f"## Alertas ({len(resultado['alertas'])})", ""]
    if costo:
        l += [f"**Plata detenida detectada: {clp(costo)}**", ""]
    for a in resultado["alertas"]:
        l += [f"### [{a['severidad']}] {a['tipo'].replace('_', ' ')} – {a['zona']}",
              a["detalle"], "", f"➜ {a['accion_sugerida']}", ""]
        fotos = [resultado["evidencias"].get(a["zona"], [])[f] for f in a.get("fotos", [])
                 if f < len(resultado["evidencias"].get(a["zona"], []))]
        if fotos:
            l += ["Evidencia: " + ", ".join(f"[foto]({p})" for p in fotos), ""]
    l += ["## Inventario por zona", ""]
    for zona, inv in resultado["inventario"].items():
        l += [f"### {zona}", "", "| Objeto | Cantidad estimada | Estado | Confianza |", "|---|---|---|---|"]
        for o in inv.get("objetos", []):
            l.append(f"| {o['tipo']} | {o.get('cantidad_min')}–{o.get('cantidad_max')} | {o.get('estado')} | "
                     f"{o.get('confianza')} |")
        l.append("")
    l += ["---", "Las cantidades son estimaciones visuales. Las diferencias se confirman con conteo ciego "
                 "antes de cualquier ajuste de inventario."]
    (salida / "reporte.md").write_text("\n".join(l), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="FAENA AI – recorrido inteligente de bajo costo")
    ap.add_argument("--video", required=True, type=Path)
    ap.add_argument("--esperado", required=True, type=Path, help="JSON con lo que el sistema dice que hay")
    ap.add_argument("--salida", default=Path("salida"), type=Path)
    ap.add_argument("--proveedor", choices=["mock", "anthropic", "bedrock"], default="mock")
    ap.add_argument("--modelo", default=os.environ.get("FAENA_VISION_MODEL", "claude-haiku-5-5"))
    ap.add_argument("--mock_respuestas", default=Path(__file__).with_name("mock_respuestas_demo.json"), type=Path)
    ap.add_argument("--cada_seg", type=float, default=1.5, help="segundos entre cuadros muestreados")
    ap.add_argument("--max_por_zona", type=int, default=8, help="tope de fotos por zona (controla el costo)")
    ap.add_argument("--lado_max", type=int, default=768, help="tamaño máximo de imagen enviada (px)")
    ap.add_argument("--min_nitidez", type=float, default=60.0)
    ap.add_argument("--umbral_repetido", type=float, default=6.0)
    ap.add_argument("--tolerancia", type=float, default=0.3, help="diferencia aceptada vs. sistema (0.3 = 30%%)")
    ap.add_argument("--hoy", default=None, help="fecha simulada AAAA-MM-DD (reloj de la demo)")
    args = ap.parse_args()

    esperado = json.loads(args.esperado.read_text(encoding="utf-8"))
    hoy = date.fromisoformat(args.hoy) if args.hoy else date.fromisoformat(esperado.get("hoy", date.today().isoformat()))
    args.salida.mkdir(parents=True, exist_ok=True)

    print(f"1/4 Extrayendo cuadros de {args.video} …")
    cuadros = extraer_cuadros(args.video, args.cada_seg, args.min_nitidez, args.umbral_repetido)
    grupos = agrupar_por_zona(cuadros, args.max_por_zona)
    total = sum(len(v) for v in grupos.values())
    tokens = sum(tokens_estimados(c.imagen, args.lado_max) for v in grupos.values() for c in v)
    print(f"    {len(cuadros)} cuadros útiles → {total} enviados, zonas: {', '.join(grupos)}")
    print(f"    tokens de imagen estimados: {tokens:,}".replace(",", "."))

    if args.proveedor == "mock":
        motor = VisionMock(args.mock_respuestas)
    elif args.proveedor == "bedrock":
        motor = VisionBedrock(os.environ.get("FAENA_BEDROCK_MODEL", "amazon.nova-lite-v1:0"), args.lado_max,
                              os.environ.get("FAENA_BEDROCK_REGION", "us-east-2"))
    else:
        motor = VisionAnthropic(args.modelo, args.lado_max)
    print(f"2/4 Analizando zonas con {motor.nombre} …")
    inventario = {}
    for zona, lista in grupos.items():
        try:
            inventario[zona] = motor.analizar(zona, lista)
        except Exception as e:  # una zona fallida no detiene el recorrido
            print(f"    ⚠ zona {zona}: {e}")
            inventario[zona] = {"zona": zona, "objetos": [], "error": str(e)}

    print("3/4 Cruzando con lo que registra el sistema …")
    alertas = cruzar(inventario, esperado, hoy, args.tolerancia)

    print("4/4 Guardando resultados …")
    resultado = {
        "obra": esperado.get("obra", "Obra"),
        "video": str(args.video),
        "fecha_analisis": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "fecha_simulada": hoy.strftime("%d/%m/%Y"),
        "motor_vision": motor.nombre,
        "es_demo": args.proveedor == "mock",
        "cuadros_analizados": total,
        "tokens_imagen_estimados": tokens,
        "inventario": inventario,
        "alertas": alertas,
        "evidencias": guardar_evidencias(grupos, args.salida),
    }
    (args.salida / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    escribir_reporte(resultado, args.salida)
    print(f"Listo: {len(alertas)} alertas → {args.salida / 'reporte.md'}")


if __name__ == "__main__":
    main()
