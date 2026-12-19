"""Exporta etiquetas humanas y recortes. Los descartes son negativos de la clase propuesta."""
import csv,json,sqlite3
from pathlib import Path
from PIL import Image

def exportar(root=Path('.vision')):
    out=root/'ejemplos'
    out.mkdir(exist_ok=True)
    with sqlite3.connect(root/'anotaciones.db') as c, (out/'manifest.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['archivo','origen','vista','track','propuesta','etiqueta','cantidad','estado','caja'])
        for k,i,tr,name,n,box in c.execute('select * from ejemplos order by id,frame,track'):
            folder=root/'jobs'/k
            frame=json.loads((folder/'result.json').read_text())['frames'][i]
            t=next(t for t in frame['items'] if t['track']==tr)
            file=f'{k}-{i}-{tr}.jpg'
            with Image.open(folder/frame['file']) as im:
                im.crop(json.loads(box)).save(out/file,quality=95)
            w.writerow([file,k,i,tr,t['clase'],name if n else '',n,'revisado' if n else 'descartado',box])
    return out/'manifest.csv'
if __name__=='__main__':print(exportar())
