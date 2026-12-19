"""Lectura local de evidencia publicada por FAENA Platform, sin modificar sus datos."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent/'FAENA AI'/'datos'/'inventarios'

def catalogo():
    result=[]
    for path in ROOT.glob('INV-*/inventario.json'):
        if path.is_symlink() or path.parent.is_symlink():continue
        try:
            d=json.loads(path.read_text())
            if d['id']!=path.parent.name:continue
            zones=[]
            for name,z in d['salas'].items():
                photos=[]
                for ref in z.get('fotos',[]):
                    fname=Path(ref).name
                    if ref!='/inventarios/'+d['id']+'/'+fname or not re.fullmatch(r'[\w.-]+\.jpg',fname):continue
                    img=path.parent/fname
                    if img.is_file() and not img.is_symlink():photos.append(fname)
                zones.append(dict(zona=name,fotos=photos,objetos=[{k:o.get(k) for k in ['tipo','cantidad','confianza']} for o in z.get('objetos',[])]))
            result.append(dict(id=d['id'],fecha=d['fecha'],motor=d['motor'],duracion=d['duracion_seg'],zonas=zones))
        except (ValueError,KeyError,TypeError,OSError,AttributeError):continue
    return sorted(result,key=lambda a:a['fecha'],reverse=True)

def foto(ref):
    for d in catalogo():
        for zone in d['zonas']:
            for name in zone['fotos']:
                if ref==d['id']+'/'+name:
                    return (ROOT/d['id']/name).read_bytes()
    raise ValueError()
