"""Genera la carta Gantt PROPUESTA de la obra desde datos/partidas.csv.

Las duraciones y la secuencia son una propuesta de Claude para que Fernando
las revise: no salen de un documento de la obra. Las fechas se calculan en
días hábiles de Chile (lunes a viernes, sin feriados) a partir de --inicio.

Uso:
    python scripts/generar_gantt.py                 # inicio provisional 04/01/2027
    python scripts/generar_gantt.py --inicio 2027-03-01

Salidas (en datos/):
    gantt.csv          lo lee la app
    gantt.xlsx         para revisar en Excel
    gantt_project.xml  para abrir en MS Project (Archivo > Abrir > XML)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
DATOS = RAIZ / "datos"
INICIO_PROVISIONAL = dt.date(2027, 1, 4)  # lunes; Fernando aún no da la fecha real

# Feriados nacionales de Chile que caen en días de semana entre enero y agosto de 2027.
FERIADOS = {
    dt.date(2027, 1, 1): "Año Nuevo",
    dt.date(2027, 3, 26): "Viernes Santo",
    dt.date(2027, 5, 21): "Día de las Glorias Navales",
    dt.date(2027, 6, 21): "Día de los Pueblos Indígenas",
    dt.date(2027, 6, 28): "San Pedro y San Pablo",
    dt.date(2027, 7, 16): "Virgen del Carmen",
}

# Secuencia propuesta: ítem -> (días hábiles, predecesoras). Todas fin-a-inicio.
# Solo partidas del presupuesto con cantidad > 0; sin gastos generales (cap. 7).
SECUENCIA: dict[str, tuple[int, list[str]]] = {
    "1.1": (5, []),
    "1.3": (85, []),  # aseo y orden: 4 meses según el presupuesto, en paralelo
    "1.2": (3, ["1.1"]),
    "1.4": (5, ["1.2"]),
    "2,1,1": (8, ["1.4"]),
    "2,2,1": (3, ["2,1,1"]),
    "2,4,1": (8, ["2,2,1"]),
    "2,6,2": (3, ["2,4,1"]),
    "2,3,2": (4, ["2,4,1"]),
    "2,2,2": (4, ["2,3,2", "2,6,2"]),
    "2,4,2": (6, ["2,2,2"]),
    "2,3,3": (6, ["2,4,2"]),
    "2,2,3": (3, ["2,3,3"]),
    "2,1,2": (4, ["2,2,3"]),
    "5.3": (10, ["2,1,2"]),
    "5.4": (10, ["2,1,2"]),
    "2,1,3": (8, ["5.3", "5.4"]),
    "2,5,3": (3, ["2,1,3"]),
    "2,4,3": (5, ["2,5,3"]),
    "2,5,2": (10, ["2,4,3"]),
    "3,2,1": (5, ["2,5,2"]),
    "2,5,1": (10, ["2,5,2"]),
    "2,6,1": (22, ["2,2,3"]),
    "3,3,1": (10, ["2,6,1"]),
    "3,3,2": (12, ["3,3,1"]),
    "2,7,1": (15, ["2,2,3"]),
    "3,1,3": (5, ["2,7,1"]),
    "2,8,1": (15, ["2,6,1"]),
    "2,9,1": (5, ["2,8,1"]),
    "2,9,2": (3, ["2,8,1"]),
    "2,9,3": (8, ["2,8,1"]),
    "2,9,4": (3, ["2,9,1"]),
    "5.5": (8, ["2,9,4"]),
    "3,1,1": (15, ["2,6,1", "3,1,3"]),
    "5.1": (18, ["3,1,1"]),
    "5.2": (10, ["5.1"]),
    "3,4,1": (5, ["3,1,1"]),
    "6": (5, ["5.2", "3,4,1", "3,3,2", "2,5,1", "3,2,1", "5.5", "2,9,2", "2,9,3", "1.3"]),
}


def es_habil(d: dt.date) -> bool:
    return d.weekday() < 5 and d not in FERIADOS


def siguiente_habil(d: dt.date) -> dt.date:
    while not es_habil(d):
        d += dt.timedelta(days=1)
    return d


def sumar_habiles(inicio: dt.date, dias: int) -> dt.date:
    """Fecha de término de una tarea de `dias` hábiles que parte en `inicio` (hábil)."""
    d, restantes = inicio, dias - 1
    while restantes > 0:
        d += dt.timedelta(days=1)
        if es_habil(d):
            restantes -= 1
    return d


def leer_partidas() -> dict[str, dict]:
    filas = list(csv.DictReader(open(DATOS / "partidas.csv", encoding="utf-8")))
    partidas, capitulo = {}, None
    for f in filas:
        if f["tipo"] == "capitulo":
            capitulo = f
        if f["tipo"] != "partida":
            continue
        item = f["item"] or capitulo["item"]  # la línea de ASEO Y ENTREGA no trae ítem
        partidas[item] = {**f, "item": item, "capitulo": capitulo["item"], "capitulo_nombre": capitulo["partida"]}
    return partidas


def calcular(inicio: dt.date) -> list[dict]:
    partidas = leer_partidas()
    faltan = set(SECUENCIA) - set(partidas)
    assert not faltan, f"ítems que no están en partidas.csv: {faltan}"
    inicio = siguiente_habil(inicio)
    fechas: dict[str, tuple[dt.date, dt.date]] = {}
    pendientes = list(SECUENCIA)
    while pendientes:
        for item in list(pendientes):
            dias, pred = SECUENCIA[item]
            if all(p in fechas for p in pred):
                ini = inicio if not pred else siguiente_habil(max(fechas[p][1] for p in pred) + dt.timedelta(days=1))
                fechas[item] = (ini, sumar_habiles(ini, dias))
                pendientes.remove(item)
    orden = sorted(SECUENCIA, key=lambda i: (fechas[i][0], i))
    tareas = []
    for n, item in enumerate(orden, 1):
        p = partidas[item]
        tareas.append({
            "id": n,
            "item": item,
            "capitulo": p["capitulo"],
            "capitulo_nombre": p["capitulo_nombre"],
            "partida": p["partida"].strip(),
            "unidad": p["unidad"],
            "cantidad": p["cantidad"],
            "inicio": fechas[item][0],
            "fin": fechas[item][1],
            "dias_habiles": SECUENCIA[item][0],
            "predecesoras": SECUENCIA[item][1],
            "estado": "propuesta",
        })
    return tareas


def escribir_csv(tareas: list[dict]) -> None:
    with open(DATOS / "gantt.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["id", "item", "capitulo", "partida", "unidad", "cantidad", "inicio", "fin",
                    "dias_habiles", "predecesoras", "estado"])
        for t in tareas:
            w.writerow([t["id"], t["item"], t["capitulo"], t["partida"], t["unidad"], t["cantidad"],
                        t["inicio"].isoformat(), t["fin"].isoformat(), t["dias_habiles"],
                        " | ".join(t["predecesoras"]), t["estado"]])


def escribir_xlsx(tareas: list[dict], inicio: dt.date) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Gantt propuesta"
    ws["A1"] = "OBRA CORINTO – CARTA GANTT PROPUESTA – duraciones por revisar"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = (f"Inicio PROVISIONAL {inicio:%d/%m/%Y}. Días hábiles de Chile. "
                "Secuencia y duraciones propuestas por Claude, no salen de un documento de la obra.")
    ws["A2"].font = Font(italic=True, color="C00000")
    cab = ["ID", "Ítem", "Partida", "Unidad", "Cantidad", "Inicio", "Fin", "Días hábiles", "Predecesoras"]
    lunes = [inicio - dt.timedelta(days=inicio.weekday())]
    fin_obra = max(t["fin"] for t in tareas)
    while lunes[-1] + dt.timedelta(days=7) <= fin_obra:
        lunes.append(lunes[-1] + dt.timedelta(days=7))
    fila_cab = 4
    for c, v in enumerate(cab + [f"{l:%d/%m}" for l in lunes], 1):
        cel = ws.cell(fila_cab, c, v)
        cel.font = Font(bold=True)
        if c > len(cab):
            cel.alignment = Alignment(text_rotation=90)
            ws.column_dimensions[get_column_letter(c)].width = 3.2
    relleno = PatternFill("solid", fgColor="4472C4")
    for r, t in enumerate(tareas, fila_cab + 1):
        valores = [t["id"], t["item"], t["partida"], t["unidad"], t["cantidad"], t["inicio"], t["fin"],
                   t["dias_habiles"], " | ".join(t["predecesoras"])]
        for c, v in enumerate(valores, 1):
            cel = ws.cell(r, c, v)
            if isinstance(v, dt.date):
                cel.number_format = "DD/MM/YYYY"
        for k, l in enumerate(lunes):
            if t["inicio"] <= l + dt.timedelta(days=4) and t["fin"] >= l:
                ws.cell(r, len(cab) + 1 + k).fill = relleno
    for col, ancho in zip("ABCDEFGHI", (5, 8, 44, 7, 9, 11, 11, 8, 26)):
        ws.column_dimensions[col].width = ancho
    ws.freeze_panes = ws.cell(fila_cab + 1, len(cab) + 1)
    wb.save(DATOS / "gantt.xlsx")


def _fecha_xml(d: dt.date, hora: str) -> str:
    return f"{d.isoformat()}T{hora}"


def escribir_project_xml(tareas: list[dict], inicio: dt.date) -> None:
    """XML de MS Project (2007+), tareas programadas automáticamente con calendario Chile."""
    caps: dict[str, str] = {}
    for t in tareas:
        caps.setdefault(t["capitulo"], t["capitulo_nombre"])
    uid_de = {t["item"]: t["id"] for t in tareas}
    partes = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Project xmlns="http://schemas.microsoft.com/project">',
        "<Name>Carta Gantt propuesta - Obra Corinto</Name>",
        "<Title>Carta Gantt PROPUESTA (duraciones por revisar)</Title>",
        f"<StartDate>{_fecha_xml(inicio, '08:00:00')}</StartDate>",
        "<ScheduleFromStart>1</ScheduleFromStart>",
        "<CalendarUID>1</CalendarUID>",
        "<MinutesPerDay>480</MinutesPerDay><MinutesPerWeek>2400</MinutesPerWeek>",
        "<Calendars><Calendar><UID>1</UID><Name>Chile</Name><IsBaseCalendar>1</IsBaseCalendar>",
        "<WeekDays>",
    ]
    for dia in range(1, 8):  # 1 = domingo
        if dia in (1, 7):
            partes.append(f"<WeekDay><DayType>{dia}</DayType><DayWorking>0</DayWorking></WeekDay>")
        else:
            partes.append(
                f"<WeekDay><DayType>{dia}</DayType><DayWorking>1</DayWorking><WorkingTimes>"
                "<WorkingTime><FromTime>08:00:00</FromTime><ToTime>12:00:00</ToTime></WorkingTime>"
                "<WorkingTime><FromTime>13:00:00</FromTime><ToTime>17:00:00</ToTime></WorkingTime>"
                "</WorkingTimes></WeekDay>")
    partes.append("</WeekDays><Exceptions>")
    for d, nombre in sorted(FERIADOS.items()):
        partes.append(
            f"<Exception><EnteredByOccurrences>0</EnteredByOccurrences><TimePeriod>"
            f"<FromDate>{_fecha_xml(d, '00:00:00')}</FromDate><ToDate>{_fecha_xml(d, '23:59:00')}</ToDate>"
            f"</TimePeriod><Occurrences>1</Occurrences><Name>{escape(nombre)}</Name><Type>1</Type>"
            f"<DayWorking>0</DayWorking></Exception>")
    partes.append("</Exceptions></Calendar></Calendars><Tasks>")

    uid, idx = 1000, 0
    for cap, nombre in caps.items():
        uid += 1
        idx += 1
        partes.append(
            f"<Task><UID>{uid}</UID><ID>{idx}</ID><Name>{escape(cap + ' ' + nombre.strip())}</Name>"
            "<Summary>1</Summary><OutlineLevel>1</OutlineLevel><Manual>0</Manual></Task>")
        for t in (x for x in tareas if x["capitulo"] == cap):
            idx += 1
            preds = "".join(
                f"<PredecessorLink><PredecessorUID>{uid_de[p]}</PredecessorUID><Type>1</Type></PredecessorLink>"
                for p in t["predecesoras"])
            restriccion = "" if t["predecesoras"] else (
                f"<ConstraintType>4</ConstraintType><ConstraintDate>{_fecha_xml(inicio, '08:00:00')}</ConstraintDate>")
            partes.append(
                f"<Task><UID>{t['id']}</UID><ID>{idx}</ID>"
                f"<Name>{escape(t['item'] + ' ' + t['partida'])}</Name><OutlineLevel>2</OutlineLevel>"
                f"<Manual>0</Manual><Start>{_fecha_xml(t['inicio'], '08:00:00')}</Start>"
                f"<Finish>{_fecha_xml(t['fin'], '17:00:00')}</Finish>"
                f"<Duration>PT{t['dias_habiles'] * 8}H0M0S</Duration><DurationFormat>7</DurationFormat>"
                f"{restriccion}<Notes>Duración propuesta, por revisar. Cantidad: {escape(t['cantidad'])} "
                f"{escape(t['unidad'])}</Notes>{preds}</Task>")
    partes.append("</Tasks></Project>")
    (DATOS / "gantt_project.xml").write_text("\n".join(partes), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inicio", type=dt.date.fromisoformat, default=INICIO_PROVISIONAL,
                    help="fecha de inicio AAAA-MM-DD (por defecto 2027-01-04, provisional)")
    args = ap.parse_args()
    tareas = calcular(args.inicio)
    escribir_csv(tareas)
    escribir_xlsx(tareas, args.inicio)
    escribir_project_xml(tareas, args.inicio)
    fin = max(t["fin"] for t in tareas)
    print(f"{len(tareas)} tareas · inicio {args.inicio:%d/%m/%Y} · término {fin:%d/%m/%Y}")


if __name__ == "__main__":
    main()
