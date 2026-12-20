"""Genera los diagramas de arquitectura de FAENA AI (SVG, PNG y draw.io) desde un solo lugar.

Uso (desde la raíz del repositorio):
    python docs/architecture/generar_diagramas.py            # SVG + .drawio
    python docs/architecture/generar_diagramas.py --png      # además PNG 4K con Chrome o Edge sin interfaz

Todo lo dibujado sale de lo verificado en el código y en la cuenta AWS el 20/12/2026 (ver docs/architecture.md).
Si cambia la arquitectura, se edita aquí y se vuelve a generar: así los tres diagramas no se contradicen.
Solo biblioteca estándar de Python. Los íconos del SVG son dibujos propios con los colores de AWS; el .drawio usa
las figuras oficiales mxgraph.aws4 que trae diagrams.net.
"""
from __future__ import annotations

import html
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FUENTE = "Arial, Helvetica, sans-serif"
NAVY = "#16243D"
GRIS = "#3B4656"
NARANJO = "#E8730C"
AZUL = "#2F6FE0"
TEAL = "#0B7F6E"

# color de cada familia de íconos: (oscuro, claro, figura oficial de draw.io)
COLORES = {
    "lambda": ("#C8511B", "#FF9900", "mxgraph.aws4.lambda"),
    "proc": ("#C8511B", "#FF9900", None),
    "video": ("#C8511B", "#FF9900", None),
    "s3": ("#3F8624", "#7AA116", "mxgraph.aws4.s3"),
    "disco": ("#3F8624", "#7AA116", None),
    "ia": ("#055F4E", "#01A88D", "mxgraph.aws4.bedrock"),
    "sfn": ("#B0084D", "#FF4F8B", "mxgraph.aws4.step_functions"),
    "ddb": ("#3B1E8C", "#7B4DE0", "mxgraph.aws4.dynamodb"),
    "datos": ("#3B1E8C", "#7B4DE0", None),
    "apigw": ("#6B2FD6", "#A975FF", "mxgraph.aws4.api_gateway"),
    "plataforma": ("#0F1B33", "#2A3F66", None),
    "red": ("#0F1B33", "#2A3F66", None),
    "gasto": ("#0F1B33", "#2A3F66", None),
    "ec2": ("#C8511B", "#FF9900", "mxgraph.aws4.ec2"),
    "agente": ("#055F4E", "#01A88D", "mxgraph.aws4.bedrock"),
    "chat": ("#0F1B33", "#2A3F66", None),
}
CONTORNO = {"telefono": "mxgraph.aws4.mobile_client", "persona": "mxgraph.aws4.user",
            "monitor": "mxgraph.aws4.client"}


def esc(t: str) -> str:
    return html.escape(t, quote=True)


def ancho(t: str, tam: float, negrita=False) -> float:
    return len(t) * tam * (0.56 if negrita else 0.52)


def envolver(t: str, tam: float, max_px: float) -> list[str]:
    palabras, lineas, actual = t.split(), [], ""
    for p in palabras:
        prueba = (actual + " " + p).strip()
        if ancho(prueba, tam) > max_px and actual:
            lineas.append(actual)
            actual = p
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    return lineas


class Lienzo:
    """Junta el SVG y las celdas de draw.io de un diagrama."""

    def __init__(self, ancho_px: int, alto_px: int, nombre: str):
        self.w, self.h, self.nombre = ancho_px, alto_px, nombre
        self.svg: list[str] = []
        self.celdas: list[str] = []
        self.n = 2
        self.dx = self.dy = 0.0      # desplazamiento para draw.io cuando se reutiliza un bloque

    # ------------------------------------------------------------------ draw.io
    def _id(self) -> str:
        self.n += 1
        return f"c{self.n}"

    def dio_caja(self, x, y, w, h, valor, estilo):
        self.celdas.append(f'<mxCell id="{self._id()}" value="{esc(valor)}" style="{estilo}" vertex="1" parent="1">'
                           f'<mxGeometry x="{x + self.dx:.0f}" y="{y + self.dy:.0f}" width="{w:.0f}" height="{h:.0f}" as="geometry"/></mxCell>')

    def dio_linea(self, pts, estilo, valor=""):
        (x1, y1), (x2, y2) = pts[0], pts[-1]
        medios = "".join(f'<mxPoint x="{x + self.dx:.0f}" y="{y + self.dy:.0f}"/>' for x, y in pts[1:-1])
        self.celdas.append(
            f'<mxCell id="{self._id()}" value="{esc(valor)}" style="{estilo}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
            f'<mxPoint x="{x1 + self.dx:.0f}" y="{y1 + self.dy:.0f}" as="sourcePoint"/><mxPoint x="{x2 + self.dx:.0f}" y="{y2 + self.dy:.0f}" as="targetPoint"/>'
            f'<Array as="points">{medios}</Array></mxGeometry></mxCell>')

    # ------------------------------------------------------------------ primitivas
    def texto(self, x, y, t, tam=24, color=GRIS, negrita=False, cursiva=False, ancla="middle", dio=True):
        self.svg.append(f'<text x="{x:.1f}" y="{y:.1f}" font-family="{FUENTE}" font-size="{tam}" fill="{color}" '
                        f'text-anchor="{ancla}"{" font-weight=\"bold\"" if negrita else ""}'
                        f'{" font-style=\"italic\"" if cursiva else ""}>{esc(t)}</text>')
        if dio:
            w = ancho(t, tam, negrita) + 10
            x0 = x - w / 2 if ancla == "middle" else (x if ancla == "start" else x - w)
            self.dio_caja(x0, y - tam, w, tam * 1.3, t,
                          f"text;html=1;strokeColor=none;fillColor=none;align={'center' if ancla == 'middle' else 'left'};"
                          f"verticalAlign=middle;fontFamily=Arial;fontSize={tam};fontColor={color};"
                          f"fontStyle={(1 if negrita else 0) + (2 if cursiva else 0)};")

    def caja(self, x, y, w, h, titulo="", estado="punteado", tam=28, color_titulo=NAVY, relleno="none", icono=None):
        trazo = {"punteado": (GRIS, 3, "10 8"), "aws": (NAVY, 5, ""), "pendiente": (NARANJO, 5, ""),
                 "futuro": (AZUL, 4, "16 10"), "teal": (TEAL, 4, ""), "externo": ("#8A94A6", 3, "6 6"),
                 "suave": ("#9AA5B5", 2.5, "8 8")}[estado]
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{relleno}" stroke="{trazo[0]}" '
                        f'stroke-width="{trazo[1]}"{f" stroke-dasharray=\"{trazo[2]}\"" if trazo[2] else ""}/>')
        estilo = (f"rounded=1;arcSize=2;html=1;fillColor={'none' if relleno == 'none' else relleno};strokeColor={trazo[0]};"
                  f"strokeWidth={trazo[1]};dashed={1 if trazo[2] else 0};verticalAlign=top;fontFamily=Arial;"
                  f"fontSize={tam};fontStyle=1;fontColor={color_titulo};container=0;")
        if estado == "aws":
            estilo = (f"shape=mxgraph.aws4.group;grIcon=mxgraph.aws4.group_aws_cloud_alt;strokeColor={NAVY};fillColor=none;"
                      f"verticalAlign=top;align=left;spacingLeft=40;fontColor={NAVY};fontSize={tam};fontStyle=1;strokeWidth=4;html=1;")
        self.dio_caja(x, y, w, h, titulo if estado == "aws" else "", estilo)
        if titulo and estado != "aws":
            tw = ancho(titulo, tam, True) + (70 if icono else 30)
            cx = x + w / 2
            self.svg.append(f'<rect x="{cx - tw / 2:.0f}" y="{y - tam * 0.75:.0f}" width="{tw:.0f}" height="{tam * 1.5:.0f}" fill="white"/>')
            if icono:
                self.icono(icono, cx - tw / 2 + 32, y, 44, dio=False)
                self.texto(cx + 22, y + tam * 0.36, titulo, tam, color_titulo, True)
            else:
                self.texto(cx, y + tam * 0.36, titulo, tam, color_titulo, True)

    def linea(self, pts, tipo="ok", etiqueta=None, pos=None, doble=False, tam=22, ancla="middle"):
        color, guion = {"ok": (NAVY, ""), "futuro": (AZUL, "14 9"), "pendiente": (NARANJO, "")}[tipo]
        d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        marca = {"ok": "fl", "futuro": "fla", "pendiente": "fln"}[tipo]
        self.svg.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="4" stroke-linejoin="round"'
                        f'{f" stroke-dasharray=\"{guion}\"" if guion else ""} marker-end="url(#{marca})"'
                        f'{f" marker-start=\"url(#{marca}i)\"" if doble else ""}/>')
        self.dio_linea(pts, f"edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;strokeColor={color};strokeWidth=3;"
                            f"endArrow=block;endFill=1;{'startArrow=block;startFill=1;' if doble else ''}"
                            f"{'dashed=1;' if guion else ''}fontFamily=Arial;fontSize={tam};")
        if etiqueta:
            px, py = pos if pos else ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2 - 12)
            for i, l in enumerate(etiqueta.split("\n")):
                w = ancho(l, tam) + 12
                x0 = px - w / 2 if ancla == "middle" else px - 6
                self.svg.append(f'<rect x="{x0:.0f}" y="{py + i * (tam + 4) - tam:.0f}" width="{w:.0f}" height="{tam + 6}" fill="white" opacity="0.92"/>')
                self.texto(px, py + i * (tam + 4), l, tam, NAVY, cursiva=True, ancla=ancla)

    def circulo(self, x, y, n, r=26):
        self.svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{NAVY}"/>')
        self.svg.append(f'<text x="{x}" y="{y + r * 0.36:.1f}" font-family="{FUENTE}" font-size="{r * 1.05:.0f}" fill="white" '
                        f'text-anchor="middle" font-weight="bold">{esc(str(n))}</text>')
        self.dio_caja(x - r, y - r, 2 * r, 2 * r, str(n),
                      f"ellipse;html=1;fillColor={NAVY};strokeColor=none;fontColor=#FFFFFF;fontStyle=1;fontSize={int(r)};fontFamily=Arial;")

    def icono(self, tipo, cx, cy, s, dio=True, etiqueta=""):
        x, y = cx - s / 2, cy - s / 2
        g = []
        if tipo in COLORES:
            c1, c2, _ = COLORES[tipo]
            gid = f"g_{tipo}"
            g.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{s}" height="{s}" rx="{s * 0.08:.1f}" fill="url(#{gid})"/>')
            w = f'stroke="white" stroke-width="{s * 0.045:.1f}" fill="none" stroke-linecap="round" stroke-linejoin="round"'
            u = s / 100
            X = lambda v: x + v * u
            Y = lambda v: y + v * u
            if tipo == "lambda":
                g.append(f'<path d="M{X(28)} {Y(80)} L{X(46)} {Y(46)} L{X(36)} {Y(22)} L{X(26)} {Y(22)} M{X(36)} {Y(22)} L{X(64)} {Y(78)} L{X(76)} {Y(78)} M{X(46)} {Y(46)} L{X(56)} {Y(62)}" {w}/>')
            elif tipo == "proc":
                g.append(f'<path d="M{X(38)} {Y(28)} L{X(22)} {Y(50)} L{X(38)} {Y(72)} M{X(62)} {Y(28)} L{X(78)} {Y(50)} L{X(62)} {Y(72)} M{X(55)} {Y(24)} L{X(45)} {Y(76)}" {w}/>')
            elif tipo == "video":
                g.append(f'<rect x="{X(20)}" y="{Y(28)}" width="{60 * u}" height="{44 * u}" rx="{3 * u}" {w}/>'
                         f'<path d="M{X(20)} {Y(38)} H{X(80)} M{X(20)} {Y(62)} H{X(80)} M{X(40)} {Y(38)} V{Y(62)} M{X(60)} {Y(38)} V{Y(62)}" {w}/>')
            elif tipo == "s3":
                g.append(f'<ellipse cx="{X(50)}" cy="{Y(30)}" rx="{30 * u}" ry="{9 * u}" {w}/>'
                         f'<path d="M{X(20)} {Y(30)} L{X(28)} {Y(74)} Q{X(50)} {Y(84)} {X(72)} {Y(74)} L{X(80)} {Y(30)}" {w}/>')
            elif tipo == "disco":
                g.append(f'<rect x="{X(22)}" y="{Y(26)}" width="{56 * u}" height="{20 * u}" rx="{3 * u}" {w}/>'
                         f'<rect x="{X(22)}" y="{Y(54)}" width="{56 * u}" height="{20 * u}" rx="{3 * u}" {w}/>'
                         f'<circle cx="{X(68)}" cy="{Y(36)}" r="{2.5 * u}" fill="white"/><circle cx="{X(68)}" cy="{Y(64)}" r="{2.5 * u}" fill="white"/>')
            elif tipo in ("ia", "agente"):
                pts = [(30, 30), (70, 30), (50, 50), (30, 70), (70, 70)]
                g.append(f'<path d="M{X(30)} {Y(30)} L{X(50)} {Y(50)} L{X(70)} {Y(30)} M{X(30)} {Y(70)} L{X(50)} {Y(50)} L{X(70)} {Y(70)} M{X(30)} {Y(30)} V{Y(70)} M{X(70)} {Y(30)} V{Y(70)}" {w}/>')
                for px, py in pts:
                    g.append(f'<circle cx="{X(px)}" cy="{Y(py)}" r="{7 * u}" fill="{c1}" stroke="white" stroke-width="{4 * u}"/>')
                if tipo == "agente":
                    g.append(f'<rect x="{X(38)}" y="{Y(6)}" width="{24 * u}" height="{10 * u}" rx="{3 * u}" fill="white"/>')
            elif tipo == "sfn":
                g.append(f'<rect x="{X(38)}" y="{Y(16)}" width="{24 * u}" height="{16 * u}" rx="{2 * u}" {w}/>'
                         f'<rect x="{X(16)}" y="{Y(66)}" width="{24 * u}" height="{16 * u}" rx="{2 * u}" {w}/>'
                         f'<rect x="{X(60)}" y="{Y(66)}" width="{24 * u}" height="{16 * u}" rx="{2 * u}" {w}/>'
                         f'<path d="M{X(50)} {Y(32)} V{Y(50)} M{X(28)} {Y(66)} V{Y(50)} H{X(72)} V{Y(66)}" {w}/>')
            elif tipo in ("ddb", "datos"):
                g.append(f'<ellipse cx="{X(50)}" cy="{Y(26)}" rx="{26 * u}" ry="{9 * u}" {w}/>'
                         f'<path d="M{X(24)} {Y(26)} V{Y(74)} Q{X(50)} {Y(90)} {X(76)} {Y(74)} V{Y(26)} M{X(24)} {Y(50)} Q{X(50)} {Y(66)} {X(76)} {Y(50)}" {w}/>')
                if tipo == "datos":
                    g.append(f'<text x="{X(50)}" y="{Y(70)}" font-family="{FUENTE}" font-size="{16 * u:.0f}" fill="white" text-anchor="middle" font-weight="bold">CSV</text>')
            elif tipo == "apigw":
                g.append(f'<path d="M{X(36)} {Y(26)} L{X(20)} {Y(50)} L{X(36)} {Y(74)} M{X(64)} {Y(26)} L{X(80)} {Y(50)} L{X(64)} {Y(74)}" {w}/>'
                         f'<path d="M{X(44)} {Y(50)} H{X(56)}" {w} stroke-dasharray="{3 * u} {4 * u}"/>')
            elif tipo == "plataforma":
                for k in (22, 44, 66):
                    g.append(f'<rect x="{X(20)}" y="{Y(k)}" width="{60 * u}" height="{14 * u}" rx="{2 * u}" {w}/>'
                             f'<circle cx="{X(30)}" cy="{Y(k + 7)}" r="{2.5 * u}" fill="white"/>')
            elif tipo == "red":
                g.append(f'<circle cx="{X(50)}" cy="{Y(50)}" r="{28 * u}" {w}/><ellipse cx="{X(50)}" cy="{Y(50)}" rx="{12 * u}" ry="{28 * u}" {w}/>'
                         f'<path d="M{X(22)} {Y(50)} H{X(78)}" {w}/>')
            elif tipo == "gasto":
                g.append(f'<circle cx="{X(50)}" cy="{Y(50)}" r="{28 * u}" {w}/>'
                         f'<text x="{X(50)}" y="{Y(62)}" font-family="{FUENTE}" font-size="{34 * u:.0f}" fill="white" text-anchor="middle" font-weight="bold">$</text>')
            elif tipo == "ec2":
                g.append(f'<rect x="{X(28)}" y="{Y(28)}" width="{44 * u}" height="{44 * u}" rx="{3 * u}" {w}/>'
                         + "".join(f'<path d="M{X(k)} {Y(16)} V{Y(28)} M{X(k)} {Y(72)} V{Y(84)} M{Y(16) - y + x} {Y(k)} H{X(28)} M{X(72)} {Y(k)} H{X(84)}" {w}/>' for k in (40, 60)))
            elif tipo == "chat":
                g.append(f'<path d="M{X(22)} {Y(28)} H{X(78)} V{Y(64)} H{X(46)} L{X(32)} {Y(78)} V{Y(64)} H{X(22)} Z" {w}/>')
        else:
            u = s / 100
            X = lambda v: x + v * u
            Y = lambda v: y + v * u
            color = NARANJO if tipo == "persona" else NAVY
            w = f'stroke="{color}" stroke-width="{s * 0.05:.1f}" fill="none" stroke-linecap="round" stroke-linejoin="round"'
            if tipo == "telefono":
                g.append(f'<rect x="{X(30)}" y="{Y(6)}" width="{40 * u}" height="{88 * u}" rx="{8 * u}" {w}/><path d="M{X(44)} {Y(14)} H{X(56)}" {w}/>')
            elif tipo == "persona":
                g.append(f'<circle cx="{X(42)}" cy="{Y(30)}" r="{16 * u}" {w}/><path d="M{X(12)} {Y(88)} Q{X(14)} {Y(54)} {X(42)} {Y(54)} Q{X(62)} {Y(54)} {X(68)} {Y(70)}" {w}/>'
                         f'<circle cx="{X(76)}" cy="{Y(76)}" r="{16 * u}" {w}/><path d="M{X(68)} {Y(76)} L{X(74)} {Y(82)} L{X(84)} {Y(70)}" {w}/>')
            elif tipo == "monitor":
                g.append(f'<rect x="{X(8)}" y="{Y(14)}" width="{84 * u}" height="{56 * u}" rx="{4 * u}" {w}/><path d="M{X(40)} {Y(70)} L{X(36)} {Y(86)} H{X(64)} L{X(60)} {Y(70)}" {w}/>'
                         f'<path d="M{X(20)} {Y(56)} L{X(36)} {Y(40)} L{X(50)} {Y(50)} L{X(78)} {Y(26)}" {w}/>')
            elif tipo == "documento":
                g.append(f'<path d="M{X(24)} {Y(8)} H{X(62)} L{X(78)} {Y(24)} V{Y(92)} H{X(24)} Z M{X(62)} {Y(8)} V{Y(24)} H{X(78)}" {w}/>'
                         f'<path d="M{X(34)} {Y(42)} H{X(68)} M{X(34)} {Y(56)} H{X(68)} M{X(34)} {Y(70)} H{X(58)}" {w}/>')
        self.svg.append("<g>" + "".join(g) + "</g>")
        if dio:
            if tipo in COLORES:
                c1, c2, forma = COLORES[tipo]
                if forma:
                    est = (f"sketch=0;outlineConnect=0;fontColor={NAVY};gradientColor={c2};gradientDirection=north;fillColor={c1};"
                           f"strokeColor=#ffffff;dashed=0;html=1;aspect=fixed;shape=mxgraph.aws4.resourceIcon;resIcon={forma};")
                    self.dio_caja(x, y, s, s, "", est)
                else:
                    self.dio_caja(x, y, s, s, etiqueta, f"rounded=1;arcSize=8;html=1;fillColor={c1};gradientColor={c2};gradientDirection=north;"
                                                       f"strokeColor=none;fontColor=#FFFFFF;fontStyle=1;fontSize={int(s * 0.16)};fontFamily=Arial;")
            elif tipo in CONTORNO:
                self.dio_caja(x, y, s, s, "", f"sketch=0;outlineConnect=0;fontColor={NAVY};strokeColor=none;"
                                              f"fillColor={NARANJO if tipo == 'persona' else NAVY};dashed=0;html=1;aspect=fixed;shape={CONTORNO[tipo]};")
            else:
                self.dio_caja(x, y, s, s, "", f"shape=note;size=16;html=1;fillColor=none;strokeColor={NAVY};strokeWidth=3;")

    def nodo(self, cx, top, tipo, titulo, subs=(), num=None, estado="ok", s=110, tt=30, ts=24):
        """Ícono con título y descripción debajo. Devuelve los puntos de anclaje."""
        cy = top + s / 2
        self.icono(tipo, cx, cy, s, etiqueta="")
        ty = top + s + tt * 1.25
        self.texto(cx, ty, titulo, tt, NAVY, True)
        y = ty
        for l in subs:
            y += ts * 1.25
            self.texto(cx, y, l, ts, GRIS, cursiva=True)
        if num is not None:
            self.circulo(cx - s / 2 - 30, top + 10, num, 25 if s >= 100 else 22)
        if estado != "ok":
            wmax = max([s + 80, ancho(titulo, tt, True) + 40] + [ancho(l, ts) + 40 for l in subs])
            self.caja(cx - wmax / 2, top - 22, wmax, y - top + ts * 0.7 + 22, "",
                      "pendiente" if estado == "pendiente" else "futuro")
        return {"cx": cx, "cy": cy, "l": cx - s / 2, "r": cx + s / 2, "t": top, "b": top + s, "tb": y + ts * 0.45}

    def rombo(self, cx, cy, w, h, lineas, tam=22):
        pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
        self.svg.append(f'<polygon points="{pts}" fill="#FFFFFF" stroke="{NAVY}" stroke-width="4"/>')
        self.dio_caja(cx - w / 2, cy - h / 2, w, h, "<br>".join(esc(l) for l in lineas),
                      f"rhombus;html=1;whiteSpace=wrap;fillColor=#FFFFFF;strokeColor={NAVY};strokeWidth=3;fontFamily=Arial;fontSize={tam};fontColor={NAVY};")
        y0 = cy - (len(lineas) - 1) * (tam + 2) / 2 + tam * 0.35
        for i, l in enumerate(lineas):
            self.svg.append(f'<text x="{cx}" y="{y0 + i * (tam + 2):.1f}" font-family="{FUENTE}" font-size="{tam}" fill="{NAVY}" '
                            f'text-anchor="middle"{" font-weight=\"bold\"" if i == 0 else ""}>{esc(l)}</text>')
        return {"cx": cx, "cy": cy, "l": cx - w / 2, "r": cx + w / 2, "t": cy - h / 2, "b": cy + h / 2}

    def pastilla(self, cx, cy, t, color=NAVY, tam=22, w=None):
        w = w or ancho(t, tam) + 40
        self.svg.append(f'<rect x="{cx - w / 2:.0f}" y="{cy - 24}" width="{w:.0f}" height="48" rx="24" fill="#FFFFFF" stroke="{color}" stroke-width="3"/>')
        self.svg.append(f'<text x="{cx}" y="{cy + tam * 0.35:.1f}" font-family="{FUENTE}" font-size="{tam}" fill="{color}" text-anchor="middle">{esc(t)}</text>')
        self.dio_caja(cx - w / 2, cy - 24, w, 48, t, f"rounded=1;arcSize=50;html=1;fillColor=#FFFFFF;strokeColor={color};strokeWidth=3;fontFamily=Arial;fontSize={tam};fontColor={color};")
        return {"l": cx - w / 2, "r": cx + w / 2, "t": cy - 24, "b": cy + 24, "cx": cx, "cy": cy}

    def ficha(self, x, y, w, tipo, titulo, lineas, estado="ok", s=80, tt=26, ts=22, alto=None):
        """Ícono a la izquierda y texto a la derecha (componentes secundarios y futuros)."""
        self.icono(tipo, x + 20 + s / 2, y + 20 + s / 2, s)
        tx = x + s + 40
        texto = envolver(titulo, tt * 1.07, w - s - 60)
        yy = y + 20 + tt
        for t in texto:
            self.texto(tx, yy, t, tt, NAVY, True, ancla="start")
            yy += tt * 1.2
        for bloque in lineas:
            for l in envolver(bloque, ts, w - s - 60):
                self.texto(tx, yy, l, ts, GRIS, ancla="start")
                yy += ts * 1.25
        h = alto or max(s + 40, yy - y + 6)
        if estado != "ok":
            self.caja(x, y, w, h, "", "pendiente" if estado == "pendiente" else "futuro")
        return h

    def tarjeta(self, x, y, w, h, tipo, titulo, campos, estado="ok", num=None, tt=26, ts=21, **_):
        """Tarjeta detallada de un modelo: campos (etiqueta, texto)."""
        borde = {"ok": NAVY, "pendiente": NARANJO, "futuro": AZUL}[estado]
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#FFFFFF" stroke="{borde}" stroke-width="{4 if estado != "ok" else 2.5}"'
                        f'{" stroke-dasharray=\"14 9\"" if estado == "futuro" else ""}/>')
        self.dio_caja(x, y, w, h, "", f"rounded=1;arcSize=4;html=1;fillColor=#FFFFFF;strokeColor={borde};strokeWidth=2;")
        s = 64
        self.icono(tipo, x + 18 + s / 2, y + 18 + s / 2, s)
        yy = y + 18 + tt
        for t in envolver(titulo, tt * 1.07, w - s - 50):
            self.texto(x + s + 32, yy, t, tt, NAVY, True, ancla="start")
            yy += tt * 1.18
        yy = max(yy, y + s + 30) + 6
        for etq, val in campos:
            lineas = envolver(f"{etq}: {val}" if etq else val, ts, w - 36)
            for i, l in enumerate(lineas):
                if i == 0 and etq:
                    resto = l[len(etq) + 1:]
                    self.svg.append(f'<text x="{x + 18}" y="{yy:.1f}" font-family="{FUENTE}" font-size="{ts}" fill="{GRIS}">'
                                    f'<tspan font-weight="bold" fill="{NAVY}">{esc(etq)}:</tspan>{esc(resto)}</text>')
                    self.dio_caja(x + 14, yy - ts, w - 28, ts * 1.3, f"<b>{esc(etq)}:</b>{esc(resto)}",
                                  f"text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=middle;fontFamily=Arial;fontSize={ts};fontColor={GRIS};")
                else:
                    self.texto(x + 18, yy, l, ts, GRIS, ancla="start")
                yy += ts * 1.28
            yy += 4
        if num is not None:
            self.circulo(x, y, num, 24)
        return {"l": x, "r": x + w, "t": y, "b": y + h, "cx": x + w / 2, "cy": y + h / 2, "fin": yy}

    def logo_aws(self, x, y, texto):
        self.svg.append(f'<rect x="{x}" y="{y}" width="64" height="64" fill="{NAVY}"/>'
                        f'<path d="M{x + 16} {y + 42} a10 10 0 0 1 4 -19 a13 13 0 0 1 24 3 a8 8 0 0 1 4 16 Z" fill="none" stroke="white" stroke-width="3.5" stroke-linejoin="round"/>')
        self.texto(x + 80, y + 42, texto, 30, NAVY, True, ancla="start", dio=False)

    def leyenda(self, x, y, w=650):
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="176" rx="8" fill="#FFFFFF" stroke="{GRIS}" stroke-width="2"/>')
        self.dio_caja(x, y, w, 176, "", f"rounded=1;arcSize=4;html=1;fillColor=#FFFFFF;strokeColor={GRIS};")
        filas = [("ok", "Implementado y verificado"), ("pendiente", "Implementado, pendiente de validación"),
                 ("futuro", "Integración futura propuesta"), ("externo", "Fuera de AWS (PC de la obra y terreno)")]
        for i, (t, txt) in enumerate(filas):
            yy = y + 36 + i * 38
            if t == "ok":
                self.linea([(x + 24, yy), (x + 110, yy)], "ok")
            elif t == "futuro":
                self.linea([(x + 24, yy), (x + 110, yy)], "futuro")
            elif t == "pendiente":
                self.caja(x + 24, yy - 14, 86, 28, "", "pendiente")
            else:
                self.caja(x + 24, yy - 14, 86, 28, "", "externo", relleno="#F3F5F8")
            self.texto(x + 130, yy + 8, txt, 23, GRIS, ancla="start")

    # ------------------------------------------------------------------ salida
    def svg_texto(self, fondo=True) -> str:
        defs = ['<defs>']
        for t, (c1, c2, _) in COLORES.items():
            defs.append(f'<linearGradient id="g_{t}" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>')
        for nombre, color in (("fl", NAVY), ("fla", AZUL), ("fln", NARANJO)):
            defs.append(f'<marker id="{nombre}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0 L10 5 L0 10 Z" fill="{color}"/></marker>')
            defs.append(f'<marker id="{nombre}i" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M10 0 L0 5 L10 10 Z" fill="{color}"/></marker>')
        defs.append('</defs>')
        cuerpo = "\n".join(self.svg)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">\n'
                + "\n".join(defs) + (f'\n<rect width="{self.w}" height="{self.h}" fill="#FFFFFF"/>' if fondo else "") + "\n" + cuerpo + "\n</svg>\n")

    def drawio_pagina(self) -> str:
        return (f'<diagram id="{self.nombre}" name="{esc(self.nombre)}"><mxGraphModel dx="1400" dy="800" grid="0" gridSize="10" guides="1" '
                f'tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" pageHeight="{self.h}" math="0" shadow="0">'
                f'<root><mxCell id="0"/><mxCell id="1" parent="0"/>{"".join(self.celdas)}</root></mxGraphModel></diagram>')


# ====================================================================================== arquitectura (actual)
def encabezado(c: Lienzo, titulo, sub):
    c.caja(20, 20, c.w - 40, c.h - 40, "", "suave")
    c.texto(80, 100, titulo, 54, NAVY, True, ancla="start")
    c.texto(80, 150, sub, 26, GRIS, cursiva=True, ancla="start")


def cuerpo_arquitectura(c: Lienzo):
    # ---------- columna exterior (fuera de AWS)
    c.caja(40, 215, 400, 1895, "", "externo", relleno="#F3F5F8")
    c.texto(240, 262, "Fuera de AWS · terreno", 26, GRIS, True)
    tel = c.nodo(240, 300, "telefono", "iPhone · Safari", ["Graba el recorrido", "en /camara o /agente"], s=110, tt=28, ts=22)
    cel = c.nodo(240, 800, "telefono", "Celular · Vision web", ["Fotos o video;", "ve y corrige"], s=110, tt=28, ts=22)
    hum = c.nodo(240, 1580, "persona", "Jefe de terreno", ["Revisa lo marcado", "«Revisar» y cuenta", "a mano"], num=16, s=110, tt=28, ts=22)

    # ---------- bloque 1: ingreso y preparación
    c.caja(480, 215, 3320, 420, "1 · Ingreso y preparación · PC de la obra (FAENA Plataforma, fuera de AWS)", "punteado")
    acc = c.nodo(700, 300, "red", "Acceso remoto", ["Wifi LAN o Cloudflare Tunnel", "link con código de acceso"], num=1)
    pla = c.nodo(1150, 300, "plataforma", "FAENA Plataforma", ["Starlette + uvicorn", "POST /api/agente/recorrido"], num=2)
    dis = c.nodo(1600, 300, "disco", "Disco local", ["datos/agente_recorridos", "video, fotos y estado.json"], num=3)
    ocv = c.nodo(2150, 300, "video", "OpenCV", ["preparar_fotogramas", "1 foto cada 0,5–30 s · máx. 300"], num=4)
    c.caja(2640, 262, 1100, 345, "Datos de obra (archivos que ya existen)", "suave", tam=24, color_titulo=GRIS)
    csv = c.nodo(2900, 320, "datos", "Datos de obra · 4 CSV", ["partidas · gantt · 41 materiales", "material_partida con OC"], num=5, s=100, tt=28, ts=22)
    vpl = c.nodo(3420, 320, "proc", "Python · ver_plan", ["Partidas activas de la semana", "y materiales esperados"], num=6, s=100, tt=28, ts=22)
    c.linea([(tel["r"] + 8, tel["cy"]), (acc["l"] - 62, acc["cy"])], etiqueta="video", pos=(470, tel["cy"] - 14))
    c.linea([(acc["r"] + 4, acc["cy"]), (pla["l"] - 62, pla["cy"])])
    c.linea([(pla["r"] + 4, pla["cy"]), (dis["l"] - 62, dis["cy"])])
    c.linea([(dis["r"] + 4, dis["cy"]), (ocv["l"] - 62, ocv["cy"])], etiqueta="video", pos=(1875, dis["cy"] - 14))
    c.linea([(csv["r"] + 4, csv["cy"]), (vpl["l"] - 58, vpl["cy"])])

    # ---------- bloque 2: AWS Cloud
    c.caja(480, 670, 3200, 800, "AWS Cloud · Ohio (us-east-2) · cuenta 861477414655", "aws", tam=28)
    c.logo_aws(480, 670, "AWS Cloud · Ohio (us-east-2)")

    # ruta paralela serverless (pila faena-corinto)
    c.caja(520, 770, 950, 680, "FAENA Vision serverless · pila faena-corinto", "pendiente", tam=24)
    k = dict(s=90, tt=25, ts=21)
    api = c.nodo(700, 815, "apigw", "API Gateway (HTTP)", ["carga en partes de 4 MB"], num="A", **k)
    lam = c.nodo(1000, 815, "lambda", "AWS Lambda", ["faena-vision-demo · API"], num="B", **k)
    sfn = c.nodo(1300, 815, "sfn", "Step Functions", ["faena-vision-demo"], num="C", **k)
    ddb = c.nodo(700, 1040, "ddb", "Amazon DynamoDB", ["cupo de 30 y correcciones"], num="D", **k)
    s3 = c.nodo(1000, 1040, "s3", "Amazon S3", ["partes, vistas, resultado"], num="E", **k)
    lan = c.nodo(1300, 1040, "lambda", "AWS Lambda", ["análisis (misma función)"], num="F", **k)
    c.caja(540, 1248, 910, 190, "", "teal")
    nl = c.nodo(700, 1268, "ia", "Nova Lite", ["escenas del video"], num="G", s=80, tt=24, ts=20)
    qw = c.nodo(1000, 1268, "ia", "Qwen3 VL 235B", ["zonas y marcas"], num="H", s=80, tt=24, ts=20)
    gm = c.nodo(1300, 1268, "ia", "Gemma 3 27B", ["conteo independiente"], num="I", s=80, tt=24, ts=20)
    c.linea([(cel["r"] + 8, cel["cy"]), (api["l"] - 56, api["cy"])], doble=True,
            etiqueta="carga · resultado ·\ncorrecciones", pos=(470, cel["cy"] - 50))
    c.linea([(api["r"] + 4, api["cy"]), (lam["l"] - 56, lam["cy"])])
    c.linea([(lam["r"] + 4, lam["cy"]), (sfn["l"] - 56, sfn["cy"])])
    c.linea([(sfn["cx"], sfn["tb"] + 4), (sfn["cx"], lan["t"] - 2)])
    c.linea([(lan["l"] - 4, lan["cy"]), (s3["r"] + 6, s3["cy"])])
    c.linea([(lam["cx"] + 15, lam["tb"] + 4), (lam["cx"] + 15, s3["t"] - 2)])
    c.linea([(lam["cx"] - 15, lam["tb"] + 4), (lam["cx"] - 15, 1008), (ddb["cx"], 1008), (ddb["cx"], ddb["t"] - 2)])
    for m in (gm, qw, nl):
        c.linea([(lan["cx"], lan["tb"] + 2), (lan["cx"], 1238), (m["cx"], 1238), (m["cx"], m["t"] - 2)])

    # ruta principal: agente de recorrido en Amazon Bedrock
    c.caja(1500, 770, 2150, 680, "Amazon Bedrock · Converse API · agente de recorrido (ruta principal)", "teal", tam=26,
           color_titulo=TEAL, icono="ia")
    pln = c.nodo(1700, 880, "agente", "Amazon Nova Pro", ["Agente planificador", "tool use · máx. 30 pasos"], num=7)
    vis = c.nodo(2150, 880, "ia", "Amazon Nova Pro", ["Identifica y clasifica", "lista cerrada de familias"], num=8)
    d1 = c.rombo(2560, 935, 250, 150, ["¿Dudoso?", "conf. < 0,7 o", "una sola foto"])
    qwc = c.nodo(2900, 880, "ia", "Qwen3 VL 235B", ["Segunda opinión ciega", "no sabe qué se busca"], num=9)
    d2 = c.rombo(2900, 1230, 250, 140, ["¿Lo ve sin pista?", "conf. ≥ 0,5"])
    desc = c.pastilla(2900, 1385, "No: se descarta en esa foto")
    c.caja(3110, 830, 520, 600, "Conteo en paralelo", "suave", tam=24, color_titulo=TEAL)
    c1 = c.nodo(3370, 900, "ia", "Qwen3 VL · razonado", ["filas × columnas × capas"], num=10, estado="pendiente", s=100, tt=27, ts=22)
    c2 = c.nodo(3370, 1125, "ia", "Qwen3 VL · cajas", ["una caja por unidad"], num=11, estado="pendiente", s=100, tt=27, ts=22)
    c.texto(3370, 1352, "+ cantidad de Nova Pro y", 21, GRIS, cursiva=True)
    c.texto(3370, 1380, "de la opinión ciega", 21, GRIS, cursiva=True)
    c.linea([(pln["r"] + 4, pln["cy"]), (vis["l"] - 62, vis["cy"])], etiqueta="orquesta las 5 herramientas",
            pos=(1925, pln["cy"] + 40))
    c.linea([(vis["r"] + 4, vis["cy"]), (d1["l"] - 2, d1["cy"])])
    c.linea([(d1["r"] + 2, d1["cy"]), (qwc["l"] - 62, qwc["cy"])], etiqueta="Sí", pos=(2740, d1["cy"] - 14))
    c.linea([(qwc["cx"], qwc["tb"] + 4), (qwc["cx"], d2["t"] - 2)])
    c.linea([(d2["cx"], d2["b"] + 2), (d2["cx"], desc["t"] - 2)])
    c.linea([(d2["r"] + 2, d2["cy"]), (3108, d2["cy"])], etiqueta="Sí", pos=(3062, d2["cy"] - 14))
    c.linea([(ocv["cx"], ocv["tb"] + 4), (ocv["cx"], vis["t"] - 4)], etiqueta="fotos JPG 1280 px", pos=(2150, 700))
    c.linea([(pla["cx"], pla["tb"] + 4), (pla["cx"], 652), (pln["cx"], 652), (pln["cx"], pln["t"] - 4)],
            etiqueta="inicia el agente: video y fecha", pos=(1425, 640))

    # ---------- bloque 3: consolidación y resultados
    c.caja(480, 1505, 3320, 605, "3 · Consolidación y resultados · PC de la obra (fuera de AWS)", "punteado")
    med = c.nodo(3370, 1585, "proc", "Python · mediana", ["conteo_consenso", "de hasta 4 conteos"], num=12, estado="pendiente")
    d3 = c.rombo(2950, 1640, 300, 170, ["¿Coinciden?", "≥ 2 conteos y", "máx. ≤ 1,5 × mín."])
    mano = c.pastilla(2950, 1815, "No: «aproximada, contar a mano»", NARANJO)
    con = c.nodo(2560, 1585, "proc", "Python · consolidar", ["mejor vista única por familia", "sin sumar tomas repetidas"], num=13)
    inf = c.nodo(2130, 1585, "documento", "Informe por partida", ["Está · Revisar · No observado", "cruce con Gantt y OC"], num=14)
    das = c.nodo(1700, 1585, "monitor", "Dashboard /agente", ["pasos en vivo, tabla", "y fotos de evidencia"], num=15)
    c.linea([(3370, 1432), (med["cx"], med["t"] - 4)])
    c.linea([(med["l"] - 4, med["cy"]), (d3["r"] + 2, d3["cy"])])
    c.linea([(d3["l"] - 2, d3["cy"]), (con["r"] + 8, con["cy"])], etiqueta="Sí", pos=(2760, d3["cy"] - 14))
    c.linea([(d3["cx"], d3["b"] + 2), (d3["cx"], mano["t"] - 2)])
    c.linea([(mano["l"] - 2, mano["cy"]), (con["cx"] + 60, mano["cy"]), (con["cx"] + 60, con["tb"] + 6)])
    c.linea([(d1["cx"], d1["b"] + 2), (d1["cx"], con["t"] - 6)], etiqueta="No", pos=(2600, 1180), ancla="start")
    c.linea([(con["l"] - 4, con["cy"]), (inf["r"] + 8, inf["cy"])])
    c.linea([(inf["l"] - 4, inf["cy"]), (das["r"] + 8, das["cy"])])
    c.linea([(pln["cx"], pln["tb"] + 4), (pln["cx"], das["t"] - 6)], etiqueta="explica el resultado\nen 3 a 6 frases",
            pos=(1720, 1250), ancla="start")
    c.linea([(das["l"] - 8, das["cy"]), (hum["r"] + 10, hum["cy"])], etiqueta="resultado y evidencia",
            pos=(1000, das["cy"] - 14))
    c.linea([(vpl["r"] + 4, vpl["cy"]), (3745, vpl["cy"]), (3745, 2065), (inf["cx"], 2065), (inf["cx"], inf["tb"] + 6)],
            etiqueta="plan de la semana: partidas, materiales esperados y OC", pos=(2950, 2050))
    c.ficha(520, 1900, 640, "ddb", "Registro auditable · SQLite", ["cada herramienta, entrada, salida y justificación; encadenado por hash"], s=70, tt=24, ts=20)
    c.ficha(1190, 1900, 560, "gasto", "Tope de gasto en IA", ["US$ 3 por recorrido y US$ 20 al mes; corta antes de llamar"], s=70, tt=24, ts=20)


def arquitectura_actual() -> Lienzo:
    """Versión simple de lo implementado: los pasos principales, sin el detalle de cada decisión (ese va en Flujo IA)."""
    c = Lienzo(3840, 2160, "Arquitectura actual")
    encabezado(c, "FAENA AI | Arquitectura actual",
               "Del video del recorrido al resultado por partida · verificado el 20/12/2026 en el código y en AWS (solo lectura)")
    c.leyenda(3150, 30)
    K = dict(s=150, tt=38, ts=28)
    # fuera de AWS
    c.caja(40, 215, 400, 1895, "", "externo", relleno="#F3F5F8")
    c.texto(240, 262, "Terreno", 30, GRIS, True)
    tel = c.nodo(240, 285, "telefono", "iPhone", ["graba el recorrido"], **K)
    cel = c.nodo(240, 950, "telefono", "Celular", ["Vision web"], **K)
    hum = c.nodo(240, 1590, "persona", "Jefe de terreno", ["revisa y cuenta", "lo dudoso"], num=8, **K)
    # 1 · ingreso
    c.caja(480, 215, 3320, 430, "Ingreso · PC de la obra (fuera de AWS)", "punteado", tam=32)
    pla = c.nodo(1550, 285, "plataforma", "FAENA Plataforma", ["recibe el video (wifi o túnel)"], num=1, **K)
    ocv = c.nodo(2200, 285, "video", "OpenCV", ["saca las fotos del video"], num=2, **K)
    dat = c.nodo(3300, 285, "datos", "Datos de obra", ["Gantt · 41 materiales · OC"], num=3, **K)
    c.linea([(tel["r"] + 10, tel["cy"]), (pla["l"] - 14, pla["cy"])], etiqueta="video del recorrido", pos=(900, tel["cy"] - 16), tam=26)
    c.linea([(pla["r"] + 10, pla["cy"]), (ocv["l"] - 14, ocv["cy"])])
    # 2 · AWS
    c.caja(480, 690, 3200, 770, "AWS Cloud", "aws")
    c.logo_aws(480, 690, "AWS Cloud · Ohio (us-east-2)")
    c.caja(1230, 790, 2410, 640, "Amazon Bedrock", "teal", tam=30, color_titulo=TEAL, icono="ia")
    pln = c.nodo(1550, 880, "agente", "Amazon Nova Pro", ["planifica: decide qué", "herramienta usar"], num=4, **K)
    vis = c.nodo(2200, 880, "ia", "Amazon Nova Pro", ["identifica los materiales"], num=5, **K)
    qw = c.nodo(3150, 880, "ia", "Qwen3 VL 235B", ["verifica a ciegas", "y cuenta dos veces"], num=6, **K)
    c.linea([(pla["cx"], pla["tb"] + 6), (pla["cx"], pln["t"] - 6)])
    c.linea([(ocv["cx"], ocv["tb"] + 6), (ocv["cx"], vis["t"] - 6)], etiqueta="fotos", pos=(2225, 745), ancla="start", tam=26)
    c.linea([(pln["r"] + 10, pln["cy"]), (vis["l"] - 14, vis["cy"])], etiqueta="orquesta", pos=(1875, pln["cy"] - 18), tam=26)
    c.linea([(vis["r"] + 10, vis["cy"]), (qw["l"] - 14, qw["cy"])], etiqueta="lo dudoso", pos=(2675, vis["cy"] - 18), tam=26)
    # ruta paralela, resumida
    c.caja(520, 790, 670, 640, "Ruta paralela · Vision serverless", "pendiente", tam=26)
    for i, (t, n) in enumerate([("apigw", "API Gateway"), ("lambda", "Lambda"), ("sfn", "Step Functions"),
                                ("s3", "Amazon S3"), ("ddb", "DynamoDB"), ("ia", "Nova Lite · Qwen · Gemma")]):
        cx, top = 640 + (i % 3) * 215, 870 + (i // 3) * 250
        c.icono(t, cx, top + 45, 90)
        for j, l in enumerate(n.split(" · ") if t == "ia" else [n]):
            c.texto(cx, top + 125 + j * 28, l, 24, NAVY, True)
    c.texto(855, 1400, "desplegada, sin validar", 24, NARANJO, True)
    c.linea([(cel["r"] + 10, cel["cy"]), (516, cel["cy"])], doble=True)
    # 3 · resultados
    c.caja(480, 1505, 3320, 605, "Resultados · PC de la obra (fuera de AWS)", "punteado", tam=32)
    con = c.nodo(3150, 1590, "proc", "Python · consolida", ["mediana de 4 conteos", "sin sumar tomas repetidas"], num=7, estado="pendiente", **K)
    inf = c.nodo(2350, 1590, "documento", "Informe por partida", ["Está · Revisar · No observado"], **K)
    das = c.nodo(1550, 1590, "monitor", "Dashboard /agente", ["pasos en vivo y fotos"], **K)
    c.linea([(qw["cx"], qw["tb"] + 6), (con["cx"], con["t"] - 26)])
    c.linea([(con["l"] - 10, con["cy"]), (inf["r"] + 14, inf["cy"])])
    c.linea([(inf["l"] - 10, inf["cy"]), (das["r"] + 14, das["cy"])])
    c.linea([(pln["cx"], pln["tb"] + 6), (das["cx"], das["t"] - 6)], etiqueta="explica el resultado", pos=(1580, 1300), ancla="start", tam=26)
    c.linea([(das["l"] - 10, das["cy"]), (hum["r"] + 14, hum["cy"])])
    c.linea([(dat["r"] + 10, dat["cy"]), (3745, dat["cy"]), (3745, 2060), (inf["cx"], 2060), (inf["cx"], inf["tb"] + 8)],
            etiqueta="cruce con el plan de la semana (Gantt y OC)", pos=(3000, 2045), tam=26)
    return c


FUTURO = [
    ("s3", "Amazon S3 · respaldo de evidencia", "pendiente",
     ["Código listo (faena/nube.py): sube cada foto con huella SHA-256.", "Apagado: falta FAENA_S3_BUCKET en .env."]),
    ("datos", "Last Planner", "futuro",
     ["Restricciones y compromisos semanales.", "Hoy el plan sale solo de la carta Gantt."]),
    ("ia", "Claude en Amazon Bedrock", "futuro",
     ["Sin habilitar en la cuenta: falta el formulario de caso de uso.", "Las llamadas de prueba fallaron."]),
    ("sfn", "Amazon Bedrock Flows", "futuro",
     ["Detector y verificador coordinados (borrador en PR 15).", "Hoy no hay flujos en la cuenta."]),
    ("agente", "Agentes especializados", "futuro",
     ["Revisión de discrepancias con OC y Gantt, solo lectura.", "Hoy no hay Bedrock Agents ni AgentCore."]),
    ("ec2", "Amazon EC2 GPU · LingBot-Map", "futuro",
     ["Reconstrucción 3D para ubicar acopios sin QR.", "Sin instancias en us-east-2."]),
    ("proc", "Detector entrenado", "futuro",
     ["Con los conteos humanos de Dataset Studio.", "Hoy todos los modelos se usan tal cual."]),
    ("chat", "WhatsApp Business y nota de voz", "futuro",
     ["Canal que ya usa terreno (código Twilio sandbox).", "Fuera del alcance del demo."]),
]

SERVICIOS = [
    ("Amazon Bedrock (Converse)", "Sí", "Nova Pro, Qwen3 VL, Nova Lite, Gemma 3"),
    ("AWS Lambda", "Sí", "faena-vision-demo (python3.12)"),
    ("AWS Step Functions", "Sí", "faena-vision-demo, 19/12 ejecuciones OK"),
    ("Amazon API Gateway", "Sí", "HTTP faena-vision-demo"),
    ("Amazon DynamoDB", "Sí", "tabla Quota de faena-corinto"),
    ("Amazon S3", "Sí", "faena-ai-dev-media-jga-2026"),
    ("Amazon CloudWatch Logs", "Sí", "logs de la Lambda, 7 días"),
    ("AWS CloudFormation", "Sí", "pila faena-corinto"),
    ("Bedrock Agents · Flows", "No", "lista vacía"),
    ("Amazon Bedrock AgentCore", "No", "sin runtimes"),
    ("Amazon EC2 (GPU)", "No", "sin instancias en us-east-2"),
    ("Amazon Rekognition", "No", "descartado, sin proyectos"),
    ("Amazon SageMaker", "No", "sin endpoints"),
    ("Claude en Bedrock", "No", "llamadas con error de acceso"),
]


def arquitectura_propuesta() -> Lienzo:
    c = Lienzo(4480, 2520, "Arquitectura propuesta")
    encabezado(c, "FAENA AI | Arquitectura propuesta · lo implementado y la evolución tecnológica",
               "Lo de arriba está verificado (20/12/2026). El bloque 4 es propuesta: nada de eso está operativo.")
    c.leyenda(3150, 30)
    cuerpo_arquitectura(c)
    # servicios consultados
    c.caja(3840, 215, 600, 1895, "Servicios AWS consultados", "punteado", tam=26)
    y = 290
    for nombre, usa, nota in SERVICIOS:
        col = "#2E7D32" if usa == "Sí" else "#9AA5B5"
        c.svg.append(f'<circle cx="3880" cy="{y - 8}" r="13" fill="{col}"/>')
        c.texto(3906, y, nombre, 24, NAVY, True, ancla="start")
        c.texto(3906, y + 30, f"{'En uso' if usa == 'Sí' else 'No se usa'}: {nota}", 20, GRIS, ancla="start")
        y += 128
    # bloque 4
    c.caja(40, 2150, 4400, 335, "4 · Evolución tecnológica · propuesta, sin desplegar", "futuro", tam=28, color_titulo=AZUL)
    x = 70
    for tipo, titulo, estado, lineas in FUTURO:
        c.ficha(x, 2195, 520, tipo, titulo, lineas, estado=estado, s=70, tt=24, ts=20, alto=265)
        x += 544
    return c


# ====================================================================================== flujo de IA
def flujo_ia() -> Lienzo:
    c = Lienzo(3840, 2160, "Flujo IA")
    encabezado(c, "FAENA AI | Flujo de la inteligencia artificial · modelos, decisiones y consenso",
               "Modelos en Amazon Bedrock, región us-east-2. El LLM decide; Python calcula; cada paso queda registrado.")
    c.leyenda(3150, 30)

    # --------------------------------------------------- ruta A
    c.caja(40, 215, 3760, 955, "A · Agente de recorrido (ruta principal) · Bedrock + Python en el PC de la obra", "teal", tam=28, color_titulo=TEAL)
    pl = c.tarjeta(80, 260, 3680, 150, "agente",
                   "Agente planificador · Amazon Nova Pro · us.amazon.nova-pro-v1:0 · Amazon (perfil de inferencia us.)",
                   [("Recibe", "fecha y video del recorrido, y la salida de cada herramienta. Decide qué herramienta usar y en qué orden: "
                               "ver_plan → preparar_fotogramas → analizar_fotogramas (tandas de 40) → verificar_material (lo dudoso) → informe_final."),
                    ("Entrega", "la explicación al jefe de terreno en 3 a 6 frases. Temperatura 0, máx. 30 pasos. No calcula: los números los hace Python.")],
                   num=7, tt=27, ts=22)
    H, Y0 = 440, 470
    k1 = c.tarjeta(80, Y0, 330, H, "video", "OpenCV (Python)",
                   [("Recibe", "el video (hasta 2 GB)"), ("Hace", "extrae 1 foto cada 0,5–30 s, máx. 300, lado 1280 px"),
                    ("Entrega", "fotos JPG numeradas"), ("Pasa a", "Nova Pro visión")], num=4)
    k2 = c.tarjeta(450, Y0, 380, H, "ia", "Amazon Nova Pro · visión",
                   [("ID", "us.amazon.nova-pro-v1:0"), ("Recibe", "1 foto + vocabulario cerrado (familias, distractores, otro_material)"),
                    ("Hace", "identifica y clasifica acopios; cuenta por filas × capas"),
                    ("Entrega", "JSON forzado: familia, cantidad, confianza, evidencia"), ("Pasa a", "validación en Python")], num=8)
    d1 = c.rombo(985, Y0 + H / 2, 230, 170, ["¿Dudoso?", "conf. < 0,7 o", "una sola foto"])
    k3 = c.tarjeta(1130, Y0, 380, H, "ia", "Qwen3 VL 235B A22B · ciega",
                   [("ID", "qwen.qwen3-vl-235b-a22b (Qwen, en Bedrock)"), ("Recibe", "la misma foto, sin decirle qué se busca"),
                    ("Hace", "análisis independiente con el mismo esquema (JSON en texto)"),
                    ("Entrega", "su propia lista y cantidad"), ("Pasa a", "¿lo confirma?")], num=9)
    d2 = c.rombo(1655, Y0 + H / 2, 230, 150, ["¿Lo ve?", "misma familia,", "conf. ≥ 0,5"])
    desc = c.pastilla(1655, Y0 + H + 70, "No: se descarta en esa foto")
    # cuatro conteos en paralelo
    c.caja(1800, Y0 - 10, 440, H + 20, "", "pendiente")
    c.texto(2020, Y0 + 30, "Cuatro conteos independientes", 24, NAVY, True)
    cont = [("ia", "Nova Pro · visión", "el conteo de la foto (paso 8)"), ("ia", "Qwen3 VL · ciega", "cantidad de la segunda opinión"),
            ("ia", "Qwen3 VL · razonado", "herramienta conteo: filas × columnas × capas"),
            ("ia", "Qwen3 VL · cajas", "una caja por unidad (Python las cuenta)")]
    for i, (t, a, b) in enumerate(cont):
        c.ficha(1815, Y0 + 46 + i * 98, 420, t, a, [b], s=52, tt=22, ts=18, alto=92)
    c.texto(2020, Y0 + H + 40, "no se cuentan: hormigón, áridos, malla, pernos", 18, GRIS, cursiva=True)
    k5 = c.tarjeta(2290, Y0, 340, H, "proc", "Python · conteo_consenso",
                   [("Recibe", "los 4 conteos; ignora vacíos y ceros"), ("Hace", "toma la mediana"),
                    ("Regla", "dudoso si hay menos de 2 conteos o el mayor supera 1,5 × el menor"),
                    ("Entrega", "cantidad y marca de duda"), ("Medido", "sacos ±25% en 11 de 13 fotos (antes 8 de 13)")], num=12, estado="pendiente")
    d3 = c.rombo(2775, Y0 + H / 2, 220, 150, ["¿Coinciden?"])
    mano = c.pastilla(2760, Y0 + H + 70, "No: contar a mano", NARANJO)
    k6 = c.tarjeta(2910, Y0, 410, 225, "proc", "Python · consolidar",
                   [("Hace", "por familia, la mejor vista única: no suma tomas repetidas (evita duplicados); excluye lo que la ciega descartó")], num=13)
    k7 = c.tarjeta(2910, Y0 + 245, 410, 225, "documento", "Python · informe por partida",
                   [("Hace", "cruza con el plan de la semana (Gantt, material_partida y OC) → Está · Revisar · No observado")], num=14)
    k8 = c.tarjeta(3360, Y0, 400, H, "monitor", "Dashboard /agente",
                   [("Muestra", "el plan y cada paso del agente en vivo, la tabla por partida, las fotos y el gasto"),
                    ("Valida", "el jefe de terreno revisa lo marcado «Revisar» y cuenta a mano lo aproximado"),
                    ("No hay", "corrección en pantalla en esta ruta")], num=15)
    c.linea([(k1["r"] + 2, k1["cy"]), (k2["l"] - 4, k2["cy"])])
    c.linea([(k2["r"] + 2, d1["cy"]), (d1["l"] - 2, d1["cy"])])
    c.linea([(d1["r"] + 2, d1["cy"]), (k3["l"] - 4, d1["cy"])], etiqueta="Sí", pos=(1085, d1["cy"] - 14))
    c.linea([(k3["r"] + 2, d2["cy"]), (d2["l"] - 2, d2["cy"])])
    c.linea([(d2["cx"], d2["b"] + 2), (d2["cx"], desc["t"] - 2)])
    c.linea([(d2["r"] + 2, d2["cy"]), (1796, d2["cy"])], etiqueta="Sí", pos=(1782, d2["cy"] - 14))
    c.linea([(2244, d2["cy"]), (k5["l"] - 4, d2["cy"])])
    c.linea([(k5["r"] + 2, d3["cy"]), (d3["l"] - 2, d3["cy"])])
    c.linea([(d3["r"] + 2, d3["cy"]), (2880, d3["cy"]), (2880, k6["cy"]), (k6["l"] - 4, k6["cy"])], etiqueta="Sí", pos=(2860, d3["cy"] - 14))
    c.linea([(d3["cx"], d3["b"] + 2), (d3["cx"], mano["t"] - 2)])
    c.linea([(mano["r"] + 2, mano["cy"]), (3115, mano["cy"]), (3115, k7["b"] + 4)])
    c.linea([(d1["cx"], d1["b"] + 2), (d1["cx"], 1035), (2895, 1035), (2895, k6["b"] - 40), (k6["l"] - 4, k6["b"] - 40)],
            etiqueta="No: ya es claro, pasa directo", pos=(2100, 1023))
    c.linea([(k6["cx"], k6["b"] + 2), (k6["cx"], k7["t"] - 4)])
    c.linea([(k7["r"] + 2, k7["cy"]), (k8["l"] - 4, k7["cy"])])
    c.linea([(3330, k6["t"] + 40), (3330, pl["b"] + 4)], etiqueta="control de calidad: «faltan segundas opiniones» → vuelve a verificar_material",
            pos=(3318, 452), ancla="end")
    for x in (k1["cx"], k2["cx"], k3["cx"]):
        c.linea([(x, pl["b"] + 2), (x, Y0 - 4)])
    c.linea([(k8["cx"], k8["b"] + 4), (k8["cx"], 1035), (3760, 1035)], etiqueta="", pos=None)
    c.texto(3740, 1025, "jefe de terreno", 20, NARANJO, True, ancla="end")
    c.ficha(80, 1065, 820, "ddb", "Registro auditable (SQLite)", ["cada herramienta: entrada, salida, IDs y justificación, encadenado por hash"], s=56, tt=22, ts=19)
    c.ficha(930, 1065, 620, "gasto", "Tope de gasto", ["Gasto.antes() corta en US$ 3 por recorrido o US$ 20 al mes"], s=56, tt=22, ts=19)

    # --------------------------------------------------- ruta B
    c.caja(40, 1215, 3760, 895, "B · FAENA Vision serverless (pila faena-corinto, desplegada) · pendiente de validación", "pendiente", tam=28)
    c.ficha(80, 1255, 1180, "sfn", "AWS Step Functions faena-vision-demo orquesta una sola tarea: Analizar → si falla, MarcarError → Fallo",
            ["La API (API Gateway → Lambda) guarda partes en S3 y el cupo en DynamoDB; la misma Lambda analiza."], s=56, tt=22, ts=19)
    HB, YB = 560, 1440
    b1 = c.tarjeta(80, YB, 330, HB, "lambda", "Lambda · FFmpeg",
                   [("Recibe", "partes desde S3"), ("Hace", "video sin audio a 3 fps, 640 px; foto: JPEG normalizado"),
                    ("Pasa a", "Nova Lite")], num="F", ts=25, tt=28)
    b2 = c.tarjeta(450, YB, 360, HB, "ia", "Amazon Nova Lite",
                   [("ID", "amazon.nova-lite-v1:0"), ("Recibe", "video preparado (hasta 15 min) o foto"),
                    ("Hace", "elige segundos candidatos → hasta 5 vistas; en foto, agrega clases"), ("Pasa a", "Qwen3 VL")], num="G", ts=25, tt=28)
    b3 = c.tarjeta(850, YB, 360, HB, "ia", "Qwen3 VL 235B A22B",
                   [("ID", "qwen.qwen3-vl-235b-a22b"), ("Recibe", "cada vista"),
                    ("Hace", "hasta 5 zonas de acopio por vista (cajas 0–1000) y cantidad inicial"), ("Pasa a", "Lambda")], num="H", ts=25, tt=28)
    b4 = c.tarjeta(1250, YB, 330, HB, "lambda", "Lambda · recortes",
                   [("Hace", "filtra cajas y recorta cada zona"), ("Límite", "20 zonas por trabajo; si hay más, error: dividir el recorrido")], ts=25, tt=28)
    c.caja(1620, YB - 10, 470, HB + 20, "", "suave")
    c.texto(1855, YB + 28, "En paralelo, por zona", 24, NAVY, True)
    par = [("ia", "Gemma 3 27B", "google.gemma-3-27b-it: clase y cantidad independiente"),
           ("ia", "Qwen3 VL 235B", "centros de cada unidad visible (marcas)"),
           ("ia", "Nova Lite", "contraste de dos mitades (bidones anchos)")]
    for i, (t, a, b) in enumerate(par):
        c.ficha(1635, YB + 55 + i * 165, 450, t, a, [b], s=56, tt=22, ts=19, alto=118)
    dB = c.rombo(2250, YB + HB / 2, 290, 200, ["¿Concuerdan?", "clase y Gemma =", "marcas = inicial"])
    si = c.pastilla(2600, YB + HB / 2 - 90, "Sí: cantidad provisional + marcas", NAVY, w=380)
    no = c.pastilla(2600, YB + HB / 2 + 90, "No: cantidad nula · revisar", NARANJO, w=380)
    b6 = c.tarjeta(2800, YB, 420, HB, "s3", "Amazon S3 + Vision web",
                   [("Guarda", "vistas, traza y resultado en demo-aws/data/<id>/"),
                    ("Muestra", "zonas, marcas y el plan de obra (Gantt y OC) por fecha"),
                    ("Valida", "una persona corrige; la corrección queda en DynamoDB")], num="E", ts=25, tt=28)
    b7 = c.tarjeta(3260, YB, 500, HB, "persona", "Revisión humana",
                   [("Por qué", "una coincidencia es provisional y cualquier desacuerdo exige revisión"),
                    ("Aviso", "sin entrenamiento ni validación con conteos independientes: no descuenta stock")], ts=25, tt=28)
    c.linea([(b1["r"] + 2, b1["cy"]), (b2["l"] - 4, b1["cy"])])
    c.linea([(b2["r"] + 2, b1["cy"]), (b3["l"] - 4, b1["cy"])])
    c.linea([(b3["r"] + 2, b1["cy"]), (b4["l"] - 4, b1["cy"])])
    c.linea([(b4["r"] + 2, b1["cy"]), (1616, b1["cy"])])
    c.linea([(2094, dB["cy"]), (dB["l"] - 2, dB["cy"])])
    c.linea([(dB["cx"], dB["t"] - 2), (dB["cx"], si["cy"]), (si["l"] - 4, si["cy"])])
    c.linea([(dB["cx"], dB["b"] + 2), (dB["cx"], no["cy"]), (no["l"] - 4, no["cy"])])
    c.linea([(si["r"] + 2, si["cy"]), (b6["l"] - 4, si["cy"])])
    c.linea([(no["r"] + 2, no["cy"]), (b6["l"] - 4, no["cy"])])
    c.linea([(b6["r"] + 2, b6["cy"]), (b7["l"] - 4, b6["cy"])], doble=True)
    return c


# ====================================================================================== salida
def navegador() -> str | None:
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(p).exists():
            return p
    return shutil.which("chromium") or shutil.which("google-chrome") or shutil.which("chrome")


def a_png(svg: Path, png: Path, w: int, h: int) -> None:
    exe = navegador()
    if not exe:
        raise SystemExit("No encontré Chrome ni Edge para convertir a PNG.")
    pagina = svg.with_suffix(".tmp.html")
    pagina.write_text(f'<!doctype html><html><body style="margin:0;background:#fff">{svg.read_text(encoding="utf-8")}</body></html>',
                      encoding="utf-8")
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}",
                    "--force-device-scale-factor=1", f"--screenshot={png}", pagina.as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    pagina.unlink()


def main() -> None:
    diagramas = [(arquitectura_actual(), "FAENA_AI_Arquitectura_Actual"),
                 (arquitectura_propuesta(), "FAENA_AI_Arquitectura_Propuesta"),
                 (flujo_ia(), "FAENA_AI_Flujo_IA")]
    for c, nombre in diagramas:
        (AQUI / f"{nombre}.svg").write_text(c.svg_texto(), encoding="utf-8")
    # versión vectorial editable pedida: la arquitectura completa
    shutil.copyfile(AQUI / "FAENA_AI_Arquitectura_Propuesta.svg", AQUI / "FAENA_AI_Arquitectura.svg")
    (AQUI / "FAENA_AI_Arquitectura.drawio").write_text(
        '<mxfile host="FAENA generar_diagramas.py">' + "".join(c.drawio_pagina() for c, _ in diagramas) + "</mxfile>\n",
        encoding="utf-8")
    if "--png" in sys.argv:
        for c, nombre in diagramas:
            a_png(AQUI / f"{nombre}.svg", AQUI / f"{nombre}.png", c.w, c.h)
    print("Listo:", ", ".join(n for _, n in diagramas))


if __name__ == "__main__":
    main()
