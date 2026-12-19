"""
Inventario por video: un recorrido (sin límite de duración) por un edificio u obra se convierte en un conteo de objetos
por sala, y dos recorridos se comparan para saber qué se movió, qué disminuyó, qué apareció y qué ya no está.

Flujo (el modelo mira, Python decide):
  1. Se toma 1 foto por segundo del video (sin límite de duración; en videos largos se reparten hasta MAX_FOTOS_VIDEO).
  2. El modelo de visión lee los CARTELES de cada foto ("Baño", "Sala de descanso", "Sala de trabajo"…).
     Python asigna cada foto a la sala del último cartel visto (función pura `asignar_zonas`).
  3. Por cada sala, el modelo cuenta los objetos (sin contar dos veces el mismo objeto visto en varias fotos).
  4. `comparar` (función pura) cruza el inventario base con el nuevo: movido, disminuyó, aumentó, nuevo, ya no está.

Los inventarios se guardan como JSON en datos/inventarios/ (sobreviven al reinicio de la demo).
"""
from __future__ import annotations

import csv
import io
import json
import os
import random
import re
import shutil
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from . import config, uso_ia
from .db import DB

CARPETA = config.DB_PATH.parent / "inventarios"
PAPELERA = config.DB_PATH.parent / "inventarios_papelera"   # lo eliminado se mueve aquí (se puede restaurar)
DURACION_MAX_SEG = None          # sin límite de duración
MAX_FOTOS_VIDEO = int(os.environ.get("FAENA_INVENTARIO_MAX_FOTOS", "120"))  # tope de fotos por video (costo)
FOTOS_POR_SEG = 1.0
MAX_FOTOS_CARTELES = 10          # fotos por llamada al leer carteles
TOKENS_CARTELES = 2000           # respuesta máxima al leer carteles (800 se quedaba corto con Nova Lite)
TOKENS_CONTEO = 4000             # respuesta máxima al contar objetos de una sala
MAX_FOTOS_SALA = 8               # fotos por sala al contar (controla costo y el límite de imágenes por llamada)
SIN_ZONA = "SIN_SALA"

# Nombre canónico de cada sala según palabras que suelen aparecer en el cartel.
SALAS = {
    "BAÑO": ("bano", "banos", "wc", "sshh", "ss hh", "servicios higienicos", "toilet", "restroom", "damas", "varones"),
    "SALA DE DESCANSO": ("descanso", "comedor", "cocina", "cafeteria", "casino", "break"),
    "SALA DE TRABAJO": ("trabajo", "oficina", "cowork", "estaciones", "workspace", "reuniones", "reunion"),
}

# Salas adicionales que se aceptan como cartel (p. ej. FAENA_INVENTARIO_SALAS="Bodega,Zona de acopio").
# Cualquier otro letrero (logo, pendón, sigla) se ignora y no cambia la sala actual.
SALAS_EXTRA = [s.strip() for s in os.environ.get("FAENA_INVENTARIO_SALAS", "").split(",") if s.strip()]

OBJETOS = [
    "silla", "mesa", "escritorio", "puerta", "monitor / pantalla", "computador / notebook", "teclado", "impresora",
    "basurero", "extintor", "lavamanos", "inodoro", "urinario", "espejo", "dispensador (papel / jabón)",
    "secador de manos", "microondas", "refrigerador", "hervidor", "cafetera", "sillón / sofá", "lámpara", "pizarra",
    "estante / repisa", "cuadro", "planta", "ventana", "caja", "mochila / bolso",
    # en obra
    "saco de cemento", "plancha", "perfil metálico", "tubería", "andamio", "alzaprima", "herramienta eléctrica",
]

PROMPT_CARTELES = """Recibes {n} fotos en orden, tomadas de un video que recorre un edificio.
Para CADA foto, indica si se ve un cartel o letrero que nombre la sala o el recinto (por ejemplo "Baño",
"Sala de descanso", "Sala de trabajo", "Zona trabajo"). Copia el texto del cartel tal como se lee. Si en la foto no se lee ningún
cartel de sala, usa null (sin comillas). No adivines: logos, pendones de eventos, letreros de salida de emergencia o nombres de empresas NO son carteles de sala.

Responde SOLO con JSON válido, sin texto adicional:
{{"fotos": [{{"i": 0, "cartel": "texto del cartel o null"}}]}}"""

PROMPT_CONTEO = """Recibes {n} fotos en orden de la sala "{sala}", tomadas de un video que recorre la sala.
Haz un inventario SOLO de los objetos que se ven claramente en las fotos.

Reglas estrictas:
- NUNCA deduzcas objetos por el tipo de sala. Que la sala se llame "{sala}" no significa que tenga lo que suele
  tener una sala así: si no ves el objeto con claridad en una foto, NO lo incluyas.
- Si dudas de qué es un objeto, o solo se ve una parte que no permite reconocerlo, déjalo fuera.
- El MISMO objeto puede aparecer en varias fotos: cuéntalo UNA sola vez (fíjate en su posición).
- No extrapoles lo que podría haber fuera de cuadro.
- Una lista vacía es una respuesta válida.

Usa preferentemente estos nombres: {catalogo}. Si ves algo relevante que no está en la lista, usa un nombre corto en español.

Por cada objeto:
- cantidad: número entero de unidades que se ven.
- confianza: "alta" (se ve completo y nítido) | "media" | "baja" (tapado, borroso o dudoso).
- ubicacion: dónde está dentro de la sala, en pocas palabras.
- fotos: índices (desde 0) de TODAS las fotos donde se ve. Obligatorio.

Responde SOLO con JSON válido, sin texto adicional:
{{"sala": "{sala}", "objetos": [{{"tipo": "...", "cantidad": 0, "confianza": "...", "ubicacion": "...", "fotos": [0]}}]}}"""

PROMPT_VERIFICACION = """Recibes {n} fotos de la sala "{sala}". Para cada objeto de la lista responde si en ESTAS fotos
se ve con claridad al menos uno. Responde "si" solo si lo ves con certeza en alguna foto; si no se ve, si está
dudoso o si solo lo supondrías por el tipo de sala, responde "no". No te dejes llevar por el nombre de la sala.

Objetos: {objetos}

Responde SOLO con JSON válido, sin texto adicional:
{{"verificacion": [{{"tipo": "...", "visible": "si" | "no", "fotos": [0]}}]}}"""

TOKENS_VERIFICACION = 1500


def filtrar_objetos(objetos: list[dict], n_fotos: int) -> tuple[list[dict], list[dict]]:
    """Primer filtro (sin IA): fuera los de confianza baja y los sin foto válida. Los vistos en una sola foto
    solo quedan si la confianza es alta. Devuelve (aceptados, descartados con motivo)."""
    aceptados, descartados = [], []
    for o in objetos:
        fotos = sorted({i for i in (o.get("fotos") or []) if isinstance(i, int) and 0 <= i < n_fotos})
        o["fotos"] = fotos
        conf = str(o.get("confianza", "")).lower()
        motivo = None
        if conf == "baja":
            motivo = "confianza baja"
        elif not fotos:
            motivo = "sin foto que lo muestre"
        elif len(fotos) == 1 and n_fotos > 1 and conf != "alta":
            motivo = "visto en una sola foto"
        (descartados if motivo else aceptados).append({**o, **({"motivo": motivo} if motivo else {})})
    return aceptados, descartados


def verificar(motor, imagenes: list, sala: str, objetos: list[dict], gasto) -> tuple[list[dict], list[dict]]:
    """Segunda pasada: pregunta sí o no por cada objeto, mostrando solo las fotos que el conteo citó."""
    if not objetos:
        return [], []
    citadas = sorted({i for o in objetos for i in o["fotos"]})
    pos = {k: j for j, k in enumerate(citadas)}
    lista = "; ".join(f'{o["tipo"]} (fotos {", ".join(str(pos[i]) for i in o["fotos"])})' for o in objetos)
    try:
        res = motor.consultar([imagenes[i] for i in citadas],
                              PROMPT_VERIFICACION.format(n=len(citadas), sala=sala, objetos=lista),
                              max_tokens=TOKENS_VERIFICACION)
    except Exception:
        return objetos, []          # si la verificación falla, queda el conteo ya filtrado
    gasto.sumar(res.pop("_uso", {}) or {}, fotos=len(citadas))
    vistos = {}
    for v in res.get("verificacion", []) if isinstance(res.get("verificacion"), list) else []:
        if isinstance(v, dict) and v.get("tipo"):
            vistos[_norm(str(v["tipo"]))] = _norm(str(v.get("visible", ""))) in ("si", "sí", "yes", "true")
    aceptados, descartados = [], []
    for o in objetos:
        if vistos.get(_norm(o["tipo"])) is True:
            aceptados.append(o)
        else:
            descartados.append({**o, "motivo": "no confirmado en la verificación"})
    return aceptados, descartados


# ------------------------------------------------------------------------------------------ funciones puras
def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def sala_de_cartel(texto: str | None, extra: list[str] | None = None) -> str | None:
    """Texto leído en un cartel → nombre canónico de la sala, o None si no es un cartel de sala (logo, pendón…)."""
    if not texto or _norm(texto) in ("", "null", "none", "ninguno", "n a"):
        return None
    n = f" {_norm(texto)} "
    for sala, claves in SALAS.items():
        if any(f" {c} " in n or n.strip().startswith(c) for c in claves):
            return sala
    for s in (SALAS_EXTRA if extra is None else extra):
        if f" {_norm(s)} " in n:
            return s.upper()
    return None                           # no es un cartel de sala: no cambia la sala actual


def asignar_zonas(carteles: list[str | None]) -> list[str]:
    """Cada foto pertenece a la sala del último cartel visto. Las fotos antes del primer cartel quedan sin sala."""
    actual, salida = SIN_ZONA, []
    for c in carteles:
        sala = sala_de_cartel(c)
        if sala:
            actual = sala
        salida.append(actual)
    return salida


def norm_tipo(t: str) -> str:
    """Clave para comparar tipos entre dos videos ("Sillas" ≈ "silla")."""
    n = _norm(t)
    palabras = [p[:-2] if p.endswith("es") and len(p) > 4 and p[-3] not in "aeiou" else p[:-1] if p.endswith("s") and len(p) > 3 else p
                for p in n.split()]
    return " ".join(palabras)


def _conteo(inv: dict) -> dict[str, dict[str, int]]:
    """{tipo_normalizado: {sala: cantidad}} y el nombre a mostrar."""
    tabla: dict[str, dict[str, int]] = {}
    for sala, datos in (inv.get("salas") or {}).items():
        for o in datos.get("objetos", []):
            try:
                q = int(o.get("cantidad") or 0)
            except (TypeError, ValueError):
                q = 0
            if q <= 0:
                continue
            k = norm_tipo(o.get("tipo", ""))
            tabla.setdefault(k, {})
            tabla[k][sala] = tabla[k].get(sala, 0) + q
    return tabla


def _nombres(*invs: dict) -> dict[str, str]:
    nombres = {}
    for inv in invs:
        for datos in (inv.get("salas") or {}).values():
            for o in datos.get("objetos", []):
                nombres.setdefault(norm_tipo(o.get("tipo", "")), o.get("tipo", ""))
    return nombres


def comparar(base: dict, nuevo: dict) -> list[dict]:
    """Diferencias entre dos inventarios, por tipo de objeto. Solo cuenta salas que se recorrieron en AMBOS videos:
    si una sala no aparece en el segundo video, no se puede decir que sus objetos ya no están.

    tipos de cambio: se_movio · disminuyo · ya_no_esta · aumento · nuevo · sin_cambio
    """
    salas_comunes = set(base.get("salas") or {}) & set(nuevo.get("salas") or {})
    a = {k: {s: q for s, q in v.items() if s in salas_comunes} for k, v in _conteo(base).items()}
    b = {k: {s: q for s, q in v.items() if s in salas_comunes} for k, v in _conteo(nuevo).items()}
    nombres = _nombres(base, nuevo)
    cambios = []
    for k in sorted(set(a) | set(b)):
        antes, despues = a.get(k, {}), b.get(k, {})
        if not antes and not despues:
            continue
        nombre = nombres.get(k, k)
        delta = {s: despues.get(s, 0) - antes.get(s, 0) for s in set(antes) | set(despues)}
        bajan = sorted(((s, -d) for s, d in delta.items() if d < 0), key=lambda x: -x[1])
        suben = sorted(((s, d) for s, d in delta.items() if d > 0), key=lambda x: -x[1])
        tot_a, tot_b = sum(antes.values()), sum(despues.values())
        base_fila = {"tipo": nombre, "antes": antes, "despues": despues, "total_antes": tot_a, "total_despues": tot_b}
        if not bajan and not suben:
            cambios.append({**base_fila, "cambio": "sin_cambio", "cantidad": 0,
                            "detalle": f"{nombre}: sin cambios ({tot_b})."})
            continue
        # 1) Lo que bajó en una sala y subió en otra se interpreta como movido.
        bajan, suben = [list(x) for x in bajan], [list(x) for x in suben]
        for baja in bajan:
            for sube in suben:
                m = min(baja[1], sube[1])
                if m <= 0:
                    continue
                cambios.append({**base_fila, "cambio": "se_movio", "cantidad": m, "desde": baja[0], "hacia": sube[0],
                                "detalle": f"{m} × {nombre} se movió de {baja[0]} a {sube[0]}."})
                baja[1] -= m
                sube[1] -= m
        # 2) Lo que sigue bajando sin destino: disminuyó (o ya no está si no queda ninguno).
        for sala, q in bajan:
            if q <= 0:
                continue
            if tot_b == 0:
                cambios.append({**base_fila, "cambio": "ya_no_esta", "cantidad": q, "sala": sala,
                                "detalle": f"{nombre}: ya no está en {sala} (había {antes.get(sala, 0)})."})
            else:
                cambios.append({**base_fila, "cambio": "disminuyo", "cantidad": q, "sala": sala,
                                "detalle": f"{nombre}: {q} menos en {sala} ({antes.get(sala, 0)} → {despues.get(sala, 0)})."})
        # 3) Lo que sigue subiendo sin origen: aumentó o es nuevo.
        for sala, q in suben:
            if q <= 0:
                continue
            tipo = "nuevo" if tot_a == 0 else "aumento"
            texto = f"{nombre}: nuevo en {sala} ({q})." if tipo == "nuevo" else \
                f"{nombre}: {q} más en {sala} ({antes.get(sala, 0)} → {despues.get(sala, 0)})."
            cambios.append({**base_fila, "cambio": tipo, "cantidad": q, "sala": sala, "detalle": texto})
    orden = {"ya_no_esta": 0, "disminuyo": 1, "se_movio": 2, "nuevo": 3, "aumento": 4, "sin_cambio": 5}
    return sorted(cambios, key=lambda c: (orden[c["cambio"]], c["tipo"]))


def salas_sin_comparar(base: dict, nuevo: dict) -> dict:
    sa, sb = set(base.get("salas") or {}), set(nuevo.get("salas") or {})
    return {"solo_en_base": sorted(sa - sb), "solo_en_nuevo": sorted(sb - sa)}


# ------------------------------------------------------------------------------------------ video
def paso_muestreo(fps, total_cuadros, por_seg=FOTOS_POR_SEG, max_fotos=MAX_FOTOS_VIDEO) -> int:
    """Cada cuántos cuadros se toma una foto: 1 por segundo, o más espaciadas si el video es largo (tope max_fotos)."""
    paso = max(1, int(round(fps / por_seg)))
    if total_cuadros and max_fotos > 0 and total_cuadros / paso > max_fotos:
        paso = int(np.ceil(total_cuadros / max_fotos))
    return paso


def extraer_fotos(ruta: Path, max_fotos: int = MAX_FOTOS_VIDEO,
                  por_seg: float = FOTOS_POR_SEG) -> tuple[list[np.ndarray], float, list[float]]:
    """Sin límite de duración: en videos largos las fotos se reparten a lo largo de todo el video (máx. max_fotos)."""
    cap = cv2.VideoCapture(str(ruta))
    if not cap.isOpened():
        raise ValueError("No se pudo abrir el video. Prueba con MP4 o MOV.")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paso = paso_muestreo(fps, total, por_seg, max_fotos)
    fotos, tiempos, i = [], [], 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        if i % paso == 0:
            ok, img = cap.retrieve()
            if ok:
                fotos.append(img)
                tiempos.append(round(i / fps, 1))
        i += 1
        if not total and max_fotos > 0 and len(fotos) >= max_fotos:
            break
    cap.release()
    if not fotos:
        raise ValueError("El video no tiene cuadros legibles.")
    return fotos, i / fps, tiempos


def _espaciados(lista: list, n: int) -> list[int]:
    if len(lista) <= n:
        return list(range(len(lista)))
    return sorted(set(np.linspace(0, len(lista) - 1, n).round().astype(int).tolist()))


def _miniatura(img: np.ndarray, ruta: Path, lado: int = 480) -> None:
    h, w = img.shape[:2]
    e = min(1.0, lado / max(h, w))
    if e < 1:
        img = cv2.resize(img, (int(w * e), int(h * e)), interpolation=cv2.INTER_AREA)
    cv2.imwrite(str(ruta), img, [cv2.IMWRITE_JPEG_QUALITY, 80])


# ------------------------------------------------------------------------------------------ análisis
def analizar(db: DB, motor, ruta_video: Path, nombre: str, iid: str | None = None) -> dict:
    """Video → inventario por sala (con el modelo de visión configurado). Guarda el JSON y las fotos de evidencia."""
    iid = iid or f"INV-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:3]}"
    carpeta = CARPETA / iid
    carpeta.mkdir(parents=True, exist_ok=True)
    fotos, duracion, tiempos = extraer_fotos(ruta_video)
    modelo = getattr(motor, "modelo", "mock")
    if modelo != "mock" and uso_ia.tope_alcanzado(db):
        raise ValueError(uso_ia.MENSAJE_TOPE)
    gasto = uso_ia.Acumulador(db, "inventario", iid, modelo)

    # 1. Carteles, en tandas
    carteles: list[str | None] = [None] * len(fotos)
    fallidas: list[float] = []
    letreros_ignorados: list[dict] = []
    primer_error: list[str] = [""]

    def leer(ini: int, fin: int, intento: int = 0) -> None:
        """Lee los carteles de fotos[ini:fin]. Si la respuesta sale cortada o falla, reintenta en dos mitades;
        si vuelve a fallar, esas fotos quedan sin leer, pero el video sigue analizándose."""
        tanda = fotos[ini:fin]
        try:
            res = motor.consultar(tanda, PROMPT_CARTELES.format(n=len(tanda)), max_tokens=TOKENS_CARTELES)
        except Exception as e:
            primer_error[0] = primer_error[0] or str(e)[:200]
            if intento == 0 and len(tanda) > 1:
                medio = ini + len(tanda) // 2
                leer(ini, medio, 1)
                leer(medio, fin, 1)
            else:
                fallidas.extend(tiempos[ini:fin])
            return
        gasto.sumar(res.pop("_uso", {}) or {}, fotos=len(tanda))
        items = res.get("fotos")
        for f in items if isinstance(items, list) else []:
            try:
                j = int(f.get("i"))
                c = f.get("cartel")
            except (TypeError, ValueError, AttributeError):
                continue
            if not (0 <= j < len(tanda)) or not isinstance(c, str) or _norm(c) in ("", "null", "none"):
                continue
            if sala_de_cartel(c) is not None:
                carteles[ini + j] = c.strip()
            else:
                letreros_ignorados.append({"segundo": tiempos[ini + j], "texto": c.strip()[:60]})

    for ini in range(0, len(fotos), MAX_FOTOS_CARTELES):
        leer(ini, min(ini + MAX_FOTOS_CARTELES, len(fotos)))
    if fotos and len(fallidas) == len(fotos):
        gasto.cerrar()
        raise RuntimeError(f"El modelo de visión no respondió en ninguna foto ({primer_error[0] or 'sin detalle'}).")
    zonas = asignar_zonas(carteles)

    # 2. Conteo por sala
    por_sala: dict[str, list[int]] = {}
    for idx, z in enumerate(zonas):
        if z != SIN_ZONA:
            por_sala.setdefault(z, []).append(idx)
    salas = {}
    for sala, idxs in por_sala.items():
        elegidas = [idxs[k] for k in _espaciados(idxs, MAX_FOTOS_SALA)]
        try:
            res = motor.consultar([fotos[k] for k in elegidas],
                                  PROMPT_CONTEO.format(n=len(elegidas), sala=sala, catalogo=", ".join(OBJETOS)),
                                  max_tokens=TOKENS_CONTEO)
            gasto.sumar(res.pop("_uso", {}) or {}, fotos=len(elegidas))
            objetos = [o for o in res.get("objetos", []) if isinstance(o, dict) and o.get("tipo")]
            objetos, descartados = filtrar_objetos(objetos, len(elegidas))
            if modelo != "mock":
                objetos, no_vistos = verificar(motor, [fotos[k] for k in elegidas], sala, objetos, gasto)
                descartados += no_vistos
            error = None
        except Exception as e:  # una sala fallida no detiene el resto
            objetos, descartados, error = [], [], str(e)[:300]
        evidencias = []
        for n, k in enumerate(elegidas):
            archivo = f"{_norm(sala).replace(' ', '_') or 'sala'}_{n:02d}.jpg"
            _miniatura(fotos[k], carpeta / archivo)
            evidencias.append(archivo)
        for o in objetos:
            o["fotos_url"] = [f"/inventarios/{iid}/{evidencias[i]}" for i in (o.get("fotos") or [])
                              if isinstance(i, int) and 0 <= i < len(evidencias)]
        salas[sala] = {"objetos": objetos, "fotos": [f"/inventarios/{iid}/{e}" for e in evidencias],
                       "segundos": [tiempos[k] for k in idxs],
                       "descartados": [{"tipo": o.get("tipo"), "cantidad": o.get("cantidad"), "motivo": o.get("motivo")}
                                       for o in descartados], **({"error": error} if error else {})}

    inv = {
        "id": iid, "nombre": nombre or iid, "fecha": datetime.now().isoformat(timespec="seconds"),
        "motor": getattr(motor, "nombre", modelo), "duracion_seg": round(duracion, 1), "fotos_video": len(fotos),
        "carteles": [{"segundo": tiempos[i], "texto": c, "sala": sala_de_cartel(c)}
                     for i, c in enumerate(carteles) if c],
        "sin_sala_seg": [tiempos[i] for i, z in enumerate(zonas) if z == SIN_ZONA],
        "salas": salas, "gasto": gasto.cerrar(), "es_base": False,
        "letreros_ignorados": letreros_ignorados, "fotos_sin_leer_seg": fallidas,
    }
    guardar(inv)
    return inv


class MotorDemo:
    """Modo demo sin IA ni costo, para mostrar el recorrido diario desde el iPhone sin claves de Bedrock.
    Responde con carteles y conteos DE EJEMPLO (no mira las fotos) y queda rotulado así en el inventario y en la UI.
    Cada video recibe pequeñas variaciones (según su id) para que la comparación con la base muestre cambios."""
    nombre = "mock (MODO DEMO – respuestas de ejemplo, sin IA)"
    modelo = "mock"
    CARTELES = {0: "Sala de trabajo", 4: "Sala de descanso", 8: "Baño"}      # segundo del video → cartel
    EJEMPLO = {
        "SALA DE TRABAJO": {"silla": 6, "mesa": 2, "monitor / pantalla": 3, "computador / notebook": 2, "basurero": 1},
        "SALA DE DESCANSO": {"silla": 4, "mesa": 1, "microondas": 1, "refrigerador": 1, "hervidor": 1},
        "BAÑO": {"lavamanos": 2, "inodoro": 2, "espejo": 2, "dispensador (papel / jabón)": 2},
    }

    def __init__(self, semilla: str = ""):
        self.azar = random.Random(semilla)
        self.vistas = 0

    def consultar(self, imagenes, texto, max_tokens=2000):
        if "Para CADA foto" in texto:
            n0, self.vistas = self.vistas, self.vistas + len(imagenes)
            return {"fotos": [{"i": i, "cartel": self.CARTELES.get(n0 + i)} for i in range(len(imagenes))]}
        m = re.search(r'de la sala "([^"]+)"', texto)
        sala = m.group(1) if m else ""
        objetos = []
        for tipo, cantidad in self.EJEMPLO.get(sala, {}).items():
            cantidad = max(0, cantidad + self.azar.choice((0, 0, 0, -1, 1)))
            if cantidad:
                objetos.append({"tipo": tipo, "cantidad": cantidad, "confianza": "media",
                                "ubicacion": "ejemplo (modo demo)", "fotos": [0, 1]})
        return {"sala": sala, "objetos": objetos}


# ------------------------------------------------------------------------------------------ almacenamiento
def _ruta(iid: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", iid or ""):
        raise ValueError("Identificador inválido")
    return CARPETA / iid / "inventario.json"


def guardar(inv: dict) -> None:
    r = _ruta(inv["id"])
    r.parent.mkdir(parents=True, exist_ok=True)
    r.write_text(json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")


def cargar(iid: str) -> dict | None:
    r = _ruta(iid)
    return json.loads(r.read_text(encoding="utf-8")) if r.exists() else None


def listar() -> list[dict]:
    if not CARPETA.exists():
        return []
    salida = []
    for r in CARPETA.glob("*/inventario.json"):
        try:
            inv = json.loads(r.read_text(encoding="utf-8"))
        except Exception:
            continue
        salida.append({k: inv.get(k) for k in ("id", "nombre", "fecha", "motor", "duracion_seg", "es_base")} |
                      {"salas": list((inv.get("salas") or {}).keys()),
                       "objetos": sum(int(o.get("cantidad") or 0) for s in (inv.get("salas") or {}).values()
                                      for o in s.get("objetos", []) if str(o.get("cantidad") or 0).isdigit())})
    return sorted(salida, key=lambda x: x.get("fecha") or "", reverse=True)


def base_actual() -> dict | None:
    for item in listar():
        if item.get("es_base"):
            return cargar(item["id"])
    return None


def marcar_base(iid: str) -> dict:
    inv = cargar(iid)
    if not inv:
        raise ValueError("No existe ese inventario")
    for item in listar():
        if item.get("es_base") and item["id"] != iid:
            otro = cargar(item["id"])
            otro["es_base"] = False
            guardar(otro)
    inv["es_base"] = True
    guardar(inv)
    return inv


def renombrar(iid: str, nombre: str) -> dict:
    inv = cargar(iid)
    if not inv:
        raise ValueError("No existe ese inventario")
    nombre = re.sub(r"\s+", " ", nombre or "").strip()[:60]
    if not nombre:
        raise ValueError("El nombre no puede quedar vacío")
    inv["nombre"] = nombre
    guardar(inv)
    return inv


def eliminar(iid: str) -> str:
    """Mueve el video (y sus fotos) a la papelera. Si era la base, queda sin base: el próximo video será la base."""
    carpeta = _ruta(iid).parent
    if not carpeta.exists():
        raise ValueError("No existe ese inventario")
    PAPELERA.mkdir(parents=True, exist_ok=True)
    destino = PAPELERA / f"{iid}__{datetime.now():%Y%m%d-%H%M%S}"
    shutil.move(str(carpeta), str(destino))
    return destino.name


def video_de(iid: str) -> Path | None:
    """El archivo de video guardado para ese inventario (para reanalizarlo)."""
    carpeta = _ruta(iid).parent
    return next(iter(sorted(carpeta.glob("video.*"))), None) if carpeta.exists() else None


def a_csv(inv: dict) -> str:
    """Inventario → CSV (sala, objeto, cantidad, ubicación, confianza), UTF-8 con BOM para que Excel lea tildes."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["sala", "objeto", "cantidad", "ubicacion", "confianza"])
    for sala, datos in (inv.get("salas") or {}).items():
        for o in datos.get("objetos", []):
            w.writerow([sala, o.get("tipo", ""), o.get("cantidad", ""), o.get("ubicacion", ""), o.get("confianza", "")])
    return "\ufeff" + buf.getvalue()


def eliminar_todos() -> int:
    ids = [i["id"] for i in listar()]
    for iid in ids:
        eliminar(iid)
    return len(ids)


def listar_papelera() -> list[dict]:
    if not PAPELERA.exists():
        return []
    salida = []
    for r in PAPELERA.glob("*/inventario.json"):
        try:
            inv = json.loads(r.read_text(encoding="utf-8"))
        except Exception:
            continue
        salida.append({"pid": r.parent.name, "id": inv.get("id"), "nombre": inv.get("nombre"), "fecha": inv.get("fecha"),
                       "eliminado": r.parent.name.rsplit("__", 1)[-1]})
    return sorted(salida, key=lambda x: x["eliminado"], reverse=True)


def restaurar(pid: str) -> dict:
    """Devuelve un video de la papelera a la lista (sin marcarlo como base)."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", pid or ""):
        raise ValueError("Identificador inválido")
    origen = PAPELERA / pid
    if not (origen / "inventario.json").exists():
        raise ValueError("No está en la papelera")
    iid = pid.rsplit("__", 1)[0]
    if _ruta(iid).parent.exists():
        raise ValueError("Ya hay un video con ese identificador en la lista")
    CARPETA.mkdir(parents=True, exist_ok=True)
    shutil.move(str(origen), str(CARPETA / iid))
    inv = cargar(iid)
    if inv.get("es_base") and base_actual() and base_actual()["id"] != iid:
        inv["es_base"] = False
        guardar(inv)
    return inv


def con_comparacion(inv: dict) -> dict:
    """El inventario + su comparación con la base (si hay una base distinta de él)."""
    base = base_actual()
    if not base or base["id"] == inv["id"]:
        return {**inv, "comparacion": None}
    return {**inv, "comparacion": {"base": {"id": base["id"], "nombre": base["nombre"], "fecha": base["fecha"]},
                                   "cambios": comparar(base, inv), **salas_sin_comparar(base, inv)}}
