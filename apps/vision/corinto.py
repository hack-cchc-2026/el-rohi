"""Cruce local del recorrido con el plan propuesto de Corinto."""
import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from collections import defaultdict

BASE = Path(__file__).resolve().parents[2] / 'datos'


def leer(nombre):
    with (BASE / (nombre + '.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))


def catalogo():
    return {m['codigo']: m['producto']+' '+m['comentario'] for m in leer('materiales')}


def familia(producto):
    for prefijo, nombre in [
        ('PINO','Tablas'), ('CEMENTO','Sacos de cemento'), ('LADRILLO','Ladrillos'),
        ('PERFIL','Perfil de acero'), ('MALLA ACMA','Malla'), ('MORTERO','Sacos de mortero'),
        ('GN','Hormigón'), ('HF','Hormigón'), ('GB','Hormigón'),
        ('PLANCHA FIERRO','Plancha de acero')]:
        if producto.startswith(prefijo):
            return nombre
    return producto


def plan(job, fecha, semana=False):
    dia = date.fromisoformat(fecha)
    desde = dia - timedelta(days=dia.weekday()) if semana else dia
    hasta = desde + timedelta(days=6 if semana else 0)
    materiales = {m['codigo']:m for m in leer('materiales')}
    nombres = {p['item']:p['partida'] for p in leer('partidas')}
    pedidos = defaultdict(lambda: defaultdict(Decimal))
    for r in leer('material_partida'):
        pedidos[r['item_partida'],r['codigo']][r['oc']] += Decimal(r['cantidad'])
    # Una sola vista por material. No sumar pasadas ni asignar una familia a varios SKU.
    vistas = defaultdict(list)
    for i, frame in enumerate(job['frames']):
        for t in frame['items']:
            if t.get('n') != 0:
                vistas[t.get('manual') or t['clase']].append((i,t))
    filas = []
    for g in leer('gantt'):
        if g['inicio'] > hasta.isoformat() or g['fin'] < desde.isoformat():
            continue
        item = g['item']
        partida = item+' · '+nombres[item]
        asignados = [k for p,k in pedidos if p == item]
        if not asignados:
            filas.append(dict(partida=partida, material='Sin material vinculado'))
        for k in asignados:
            m = materiales[k]
            oc = pedidos[item,k]
            grupo = familia(m['producto'])
            exactas = vistas[k]
            candidatos = exactas or vistas[grupo]
            unica = sum(familia(x['producto'])==grupo for x in materiales.values())==1
            posibles = [(i,t) for i,t in candidatos if exactas or
                         (unica and (t.get('acuerdo') or t.get('manual')))]
            mejor = max(posibles or candidatos, key=lambda v:v[1].get('n') or v[1].get('piezas') or 0, default=(None,{}))
            i,t = mejor
            estado = ('Sí · manual' if exactas else 'Sí · provisional' if posibles
                      else 'Revisar tipo' if candidatos else 'No observado')
            cantidad = t.get('n',t.get('piezas')) if posibles else None
            if m['unidad'] in ('KG','M3'):
                cantidad = None
            filas.append(dict(partida=partida, material=k+' · '+m['producto']+' '+m['comentario'],
                              estado=estado, frame=i, cantidad=cantidad, unidad=m['unidad'],
                              oc=', '.join(oc), esperado=str(sum(oc.values()))))
    return dict(inicio=str(desde),fin=str(hasta),filas=filas)


def piezas(path, frame, t):
    from PIL import Image
    box = tuple(t['caja'])
    clase = t['clase']
    if clase == 'Tablas':
        from conteo import contar
        res = contar(path.read_bytes(),dict(id=path.parent.name,size=frame['size']),box)
        return dict(zona=res['zona'] or box, figuras=[s['p'] for s in res['segmentos']])
    frase = {'Fierro':'tied bundle of rebar','Ladrillos':'individual brick',
             'Sacos de cemento':'individual cement bag','Sacos de mortero':'mortar bag',
             'Bloques de hormigón':'individual concrete block','Perfil de acero':'steel beam',
             'Plancha OSB / terciado':'plywood sheet'}.get(clase)
    figuras = []
    if frase:
        from detector import detectar
        with Image.open(path) as im:
            crop = im.convert('RGB').crop(box)
        for d in detectar(crop,.30,[(clase,frase,'')],True):
            x,y,r,b = d['caja']
            if r>x and b>y:
                figuras.append([[x,y],[r,y],[r,b],[x,b]])
    return dict(zona=box, figuras=figuras)


def referencias():
    """Solo ejemplos revisados por personas, sin modificar la base de Studio."""
    import sqlite3
    from contextlib import closing
    studio = BASE.parent / 'apps/studio'
    db = studio / 'data/studio.db'
    if not db.is_file():
        return []
    with (studio/'catalogo/catalogo_materiales.csv').open(encoding='utf-8-sig') as f:
        clases = {m['id']:m['nombre_comercial'] for m in csv.DictReader(f)}
    root = (studio/'data/imagenes_originales').resolve()
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as c:
        rows = c.execute("""SELECT DISTINCT i.id, i.archivo, c.clase_id
            FROM imagenes i JOIN conteos c ON i.id=c.imagen_id
            WHERE i.estado='VALIDADO' AND c.estado='VALIDADO'
            AND i.id!='IMG-00016' ORDER BY i.id""")
        ejemplos = []
        for id_, archivo, clase in rows:
            path = (root/archivo).resolve()
            if clase in clases and root in path.parents and path.is_file():
                ejemplos.append((id_,clases[clase],path))
        return ejemplos
