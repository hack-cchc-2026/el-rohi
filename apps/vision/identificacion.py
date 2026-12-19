"""Identificación de materiales de obra: vocabulario, fusión de cajas, árbitro con Bedrock y estimación de unidades.

Flujo (el detector propone, dos opiniones independientes confirman):
  1. Grounding DINO busca SOLO materiales de obra, con frases en inglés y varios sinónimos por clase.
     Cada sinónimo se mapea al nombre del catálogo (MAT / código FAENA-DATASET).
  2. Cajas casi iguales de clases distintas son la MISMA pila: se fusionan y se guardan las alternativas.
  3. CLIP clasifica el recorte contra el mismo vocabulario cerrado (más "fondo"), con varias frases por clase.
  4. Si DINO y CLIP coinciden y DINO supera su umbral: "Confirmado".
     Si no, el recorte va a Amazon Nova Pro (Bedrock) con la lista cerrada; responde la clase o "no_se".
     Dos de tres opiniones iguales: "Confirmado por árbitro". Si no: "Por revisar".
  5. Unidades: una caja es una pila o zona, no una unidad. Nova Pro estima unidades sobre el recorte de cada pila
     confirmada, con un rango; siempre queda rotulado como estimado y null si no hay evidencia.
"""
import base64
import io
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

# nombre en el catálogo, código FAENA-DATASET, frases para DINO, frases para CLIP, umbral DINO
VOCAB = [
    ("Perfil de acero", "", ["stacked structural steel profiles"], ["stacked steel beams", "hollow steel sections"], .35),
    ("Hormigón", "", ["fresh wet concrete"], ["freshly mixed wet concrete"], .4),
    ("Plancha de acero", "", ["steel plates"], ["stacked flat steel plates"], .35),
    ("Sacos de mortero", "", ["bags of grout"], ["bags labelled mortar or grout"], .35),
    ("Fierro", "ACE-BCO", ["bundle of steel rebar", "steel reinforcing bars"],
     ["a bundle of steel rebar", "stacked steel reinforcing bars", "ribbed iron rods tied together"], .30),
    ("Ladrillos", "ALB-LAD", ["stack of red clay bricks", "red bricks"],
     ["a stack of red clay bricks", "hollow red bricks", "a pile of orange bricks"], .28),
    ("Bloques de hormigón", "ALB-BLO", ["grey concrete blocks", "cinder block"],
     ["grey concrete blocks", "a stack of cinder blocks", "concrete masonry units"], .28),
    ("Sacos de cemento", "CEM-SCE", ["cement bags", "sacks"],
     ["cement bags", "a pile of white sacks", "bags of mortar"], .30),
    ("Tablas", "MAD-TAB", ["stack of lumber planks", "wooden boards"],
     ["a stack of lumber planks", "wooden boards", "sawn timber"], .28),
    ("Pallet", "", ["wooden pallet"], ["a wooden pallet"], .35),
    ("Tubería PVC", "TUB-PVS", ["PVC pipes", "plastic pipes"],
     ["orange PVC pipes", "white plastic pipes", "a bundle of plastic tubes"], .35),
    ("Malla", "ACE-MAL", ["welded wire mesh"], ["welded steel wire mesh sheets", "rolls of wire mesh"], .33),
    ("Plancha OSB / terciado", "MAD-OSB", ["stack of plywood sheets", "OSB boards"],
     ["a stack of plywood sheets", "oriented strand boards"], .33),
    ("Alzaprima", "AND-ALZ", ["steel shoring props"], ["steel shoring props", "adjustable metal props"], .35),
    ("Andamio", "AND-MAR", ["scaffolding"], ["scaffolding frames"], .35),
    ("Bidón", "", ["plastic jerrycan", "plastic canister"],
     ["a blue plastic jerrycan", "plastic canisters with handles", "jugs of liquid"], .30),
    ("Balde", "", ["plastic bucket"], ["a plastic bucket", "a paint pail"], .33),
    ("Carretilla", "", ["wheelbarrow"], ["a wheelbarrow"], .35),
    ("Betonera", "", ["concrete mixer"], ["a concrete mixer"], .35),
]
FONDO = ("Fondo", ["an empty floor", "a wall", "the sky", "a building under construction"])
NOMBRES = [n for n, *_ in VOCAB]
CODIGO = {n: c for n, c, *_ in VOCAB}
UMBRAL = {n: u for n, _, _, _, u in VOCAB}


def clases_dino():
    """(nombre, frase) por sinónimo: el detector agrupa por frase y aquí todas vuelven al nombre del catálogo."""
    return [(n, frase, "") for n, _, frases, _, _ in VOCAB for frase in frases]


def iou(a, b):
    l, t, r, k = a
    x, y, w, h = b
    o = max(0, min(r, w) - max(l, x)) * max(0, min(k, h) - max(t, y))
    return o / max(1, (r - l) * (k - t) + (w - x) * (h - y) - o)


def fusionar(dets, umbral_iou=.6):
    """NMS entre clases: una caja casi igual a otra es la misma pila. Queda la de mayor puntaje y se anotan
    las demás clases como alternativas (con su puntaje)."""
    salida = []
    for d in sorted(dets, key=lambda d: -d["puntaje"]):
        igual = next((s for s in salida if iou(d["caja"], s["caja"]) > umbral_iou), None)
        if igual is None:
            salida.append(dict(d, alternativas={d["clase"]: d["puntaje"]}))
        else:
            igual["alternativas"].setdefault(d["clase"], d["puntaje"])
    return [s for s in salida if s["puntaje"] >= UMBRAL.get(s["clase"], .30)]


def decidir(dino, dino_puntaje, clip, arbitro):
    """Etiqueta final y estado a partir de las tres opiniones. arbitro es None si no se consultó."""
    if clip == dino and dino_puntaje >= UMBRAL.get(dino, .30):
        return dino, "confirmado"
    if arbitro in (dino, clip) and arbitro in NOMBRES:
        return arbitro, "confirmado_arbitro"
    return dino, "revisar"


# ------------------------------------------------------------------------------------- Bedrock (Nova Pro)
MODELO = os.environ.get("FAENA_VISION_BEDROCK_MODEL", "amazon.nova-pro-v1:0")
REGION = os.environ.get("FAENA_BEDROCK_REGION", "us-east-2")
PRECIO = {"us.amazon.nova-pro-v1:0": (0.80, 3.20), "amazon.nova-pro-v1:0": (0.80, 3.20),
          "us.amazon.nova-lite-v1:0": (0.06, 0.24), "amazon.nova-lite-v1:0": (0.06, 0.24)}   # US$/MTok, referencial
TOPE_MES_USD = float(os.environ.get("FAENA_IA_TOPE_MES_USD", "5"))
GASTO = Path(".vision/gasto_bedrock.jsonl")

PROMPT_ARBITRO = """Esta foto es un recorte de una obra de construcción. ¿Qué material ocupa la mayor parte del recorte?
Elige EXACTAMENTE uno de esta lista cerrada: {lista}.
Si no lo distingues con claridad, o no es ninguno de la lista, responde "no_se". No adivines.
Pistas: fierro = barras de acero estriadas (oscuras u oxidadas, amarradas en paquete); tubería = tubos huecos lisos
(se ve el agujero en la punta); ladrillos = piezas rojas o anaranjadas de arcilla; bloques = piezas grises de hormigón;
tablas = piezas de madera aserrada largas y angostas, apiladas (se ven muchos cantos); plancha OSB / terciado = láminas
anchas y delgadas de madera prensada o chapas, del tamaño de un tablero; malla = rejilla de alambres soldados;
bidón = envase plástico con asa y tapa para líquidos; sacos = bolsas de papel o plástico rellenas de polvo.
Responde SOLO JSON: {{"material": "...", "confianza": "alta|media|baja"}}"""

PROMPT_UNIDADES = """Esta foto es un recorte de una obra donde hay {material}. Estima cuántas UNIDADES de {material} se ven
(por ejemplo, barras individuales, ladrillos, sacos o tablas). Cuenta solo lo que se ve; no supongas lo que está oculto
dentro de la pila. Si no puedes distinguir unidades, usa null.
Responde SOLO JSON: {{"estimado": n o null, "minimo": n o null, "maximo": n o null, "como": "qué contaste, en pocas palabras"}}"""


def gasto_mes():
    mes = datetime.now().strftime("%Y-%m")
    if not GASTO.exists():
        return 0.0
    total = 0.0
    for linea in GASTO.read_text().splitlines():
        try:
            r = json.loads(linea)
        except ValueError:
            continue
        if r.get("mes") == mes:
            total += r.get("usd", 0)
    return total


def tope_alcanzado():
    return TOPE_MES_USD > 0 and gasto_mes() >= TOPE_MES_USD


def _registrar(uso, motivo, ref):
    p = PRECIO.get(MODELO, (0, 0))
    usd = (uso.get("inputTokens", 0) * p[0] + uso.get("outputTokens", 0) * p[1]) / 1e6
    GASTO.parent.mkdir(exist_ok=True)
    with GASTO.open("a") as f:
        f.write(json.dumps(dict(ts=time.time(), mes=datetime.now().strftime("%Y-%m"), modelo=MODELO, motivo=motivo,
                                ref=ref, tokens_entrada=uso.get("inputTokens", 0),
                                tokens_salida=uso.get("outputTokens", 0), usd=round(usd, 6))) + "\n")
    return usd


_cliente = None


def cliente():
    global _cliente
    if _cliente is None:
        try:
            import boto3
            _cliente = boto3.client("bedrock-runtime", region_name=REGION)
        except ImportError:          # el entorno de Vision no trae boto3: se usa el AWS CLI, como vision.py
            _cliente = ClienteCLI()
    return _cliente


class ClienteCLI:
    """converse() por el AWS CLI (perfil AWS_PROFILE). Las imágenes viajan en base64 dentro del JSON de entrada."""

    def converse(self, **kw):
        import subprocess
        import tempfile
        cuerpo = json.loads(json.dumps(kw, default=lambda b: base64.b64encode(b).decode()))
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(cuerpo, f)
            f.flush()
            perfil = ["--profile", os.environ["AWS_PROFILE"]] if os.environ.get("AWS_PROFILE") else []
            salida = subprocess.check_output(
                ["aws", *perfil, "--region", REGION, "--no-cli-pager", "--output", "json", "bedrock-runtime", "converse",
                 "--cli-binary-format", "base64", "--cli-input-json", Path(f.name).as_uri()],
                env=dict(os.environ, AWS_MAX_ATTEMPTS="2"), timeout=120)
        return json.loads(salida)


def _jpeg(im, lado=768):
    im = im.convert("RGB")
    if max(im.size) > lado:
        k = lado / max(im.size)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _json(texto):
    m = re.search(r"\{.*\}", texto, re.S)
    return json.loads(m.group(0)) if m else {}


def consultar(im, texto, motivo, ref, max_tokens=300):
    """Una llamada a Nova Pro con un recorte. Devuelve (json, usd). Sin credenciales o con el tope alcanzado: ({}, 0)."""
    if tope_alcanzado():
        return {}, 0.0
    r = cliente().converse(modelId=MODELO, messages=[{"role": "user", "content": [
        {"image": {"format": "jpeg", "source": {"bytes": _jpeg(im)}}}, {"text": texto}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0})
    usd = _registrar(r.get("usage", {}), motivo, ref)
    salida = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    try:
        return _json(salida), usd
    except ValueError:
        return {}, usd


def recorte(im, caja, margen=.06):
    x, y, r, b = caja
    mx, my = (r - x) * margen, (b - y) * margen
    return im.crop((max(0, x - mx), max(0, y - my), min(im.width, r + mx), min(im.height, b + my)))


def arbitrar(im, caja, ref=""):
    """Clase según Nova Pro (lista cerrada) o None si no sabe. Devuelve (clase, confianza, usd)."""
    res, usd = consultar(recorte(im, caja), PROMPT_ARBITRO.format(lista=", ".join(NOMBRES)), "arbitro", ref)
    nombre = str(res.get("material", "")).strip()
    canon = {n.lower(): n for n in NOMBRES}
    return canon.get(nombre.lower()), res.get("confianza"), usd


def estimar_unidades(im, caja, material, ref=""):
    res, usd = consultar(recorte(im, caja), PROMPT_UNIDADES.format(material=material.lower()), "unidades", ref)
    def entero(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 100000 else None
    est = entero(res.get("estimado"))
    if est is None:
        return None, usd
    lo, hi = entero(res.get("minimo")), entero(res.get("maximo"))
    return dict(estimado=est, minimo=lo if lo is not None and lo <= est else est,
                maximo=hi if hi is not None and hi >= est else est,
                como=str(res.get("como", ""))[:120], tipo="estimado_ia", modelo=MODELO), usd


def bedrock_disponible():
    return os.environ.get("FAENA_VISION_ARBITRO", "0") == "1" and bool(os.environ.get("AWS_PROFILE") or
                                                                     os.environ.get("AWS_ACCESS_KEY_ID"))
