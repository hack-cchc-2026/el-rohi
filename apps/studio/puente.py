import json,time,sys,traceback
from pathlib import Path
from app import config,imagenes,predicciones
from app.main_db import get_db
config.asegurar_carpetas()
db=get_db()
import os
jobs=Path(os.environ.get('FAENA_VISION_JOBS',str(config.RAIZ.parent/'vision'/'.vision'/'jobs')))
seen={}
def sync():
    for p in jobs.glob('*/result.json'):
        stamp=p.stat().st_mtime_ns
        if seen.get(p)==stamp:continue
        j=json.loads(p.read_text())
        for i,f in enumerate(j['frames']):
            if j['video'] and not f.get('clave'):continue
            path=p.parent/f['file']
            if path.parent!=p.parent or path.suffix!='.jpg':raise ValueError('Vista inválida')
            iid=imagenes.importar_bytes(db,path.read_bytes(),f"{j['id'][:12]}-{i}.jpg","Vision",dict(grupo_escena=j['id'],procedencia='FAENA Vision',licencia='Uso interno, revisar antes de entrenar'))['imagen']['id']
            # DINO entrega zonas/pilas (formato 'dino', se evalúa como grupo); YOLO entrega unidades ('yolo_json').
            dino=[t for t in f['items'] if 'DINO' in t.get('modelo','') and 'YOLO' not in t.get('modelo','')]
            yolo=[t for t in f['items'] if t not in dino]
            piloto=j.get('piloto',[]) if i==0 else []
            for model,items,formato in [('Vision DINO',dino,'dino'),('Vision YOLO',yolo,'yolo_json'),('YOLO piloto',piloto,'yolo_json')]:
                if not items:continue
                obj=dict(origen=j['id'],vista=i,modelo=model,dimensiones=f['size'],detecciones=items) if formato=='dino' else items
                raw=json.dumps(obj,sort_keys=True).encode()
                predicciones.importar(db,raw,'vision.json',iid,model,'local','Vision',formato)
        seen[p]=stamp
if __name__=='__main__':
    while True:
        try:sync()
        except Exception:
            if '--continuo' not in sys.argv:raise
            traceback.print_exc()
        if '--continuo' not in sys.argv:break
        time.sleep(15)
    print(db.uno('select count(*) n from imagenes'),db.uno('select count(*) n from lotes_prediccion'))
