"""Prepara el dataset público de ladrillos en apps/vision/modelo/datos/ladrillos (ejecutar desde apps/vision:
   cd apps/vision && python ../../scripts/preparar_ladrillos.py). Descarga ~157 MB desde Zenodo (CC BY 4.0, citar a los autores)."""
"""Štursa et al., Bricks Detection Dataset, doi:10.5281/zenodo.18952529 CC BY 4.0."""
import zipfile,hashlib,json,requests,shutil
from pathlib import Path
from PIL import Image
import io
folder=Path('modelo/datos')
out=folder/'ladrillos'
url='https://zenodo.org/records/18952529/files/2026-03-17_CIDET_VO3_BricksDetectionDataset.zip'
def obtener(a,b):
    r=requests.get(url,headers={'Range':f'bytes={a}-{b}'},stream=True,timeout=90)
    if r.status_code!=206 or not r.headers['Content-Range'].startswith(f'bytes {a}-{b}/'):raise ValueError(r.status_code)
    with (folder/'indice').open('r+b') as f:
        f.seek(a)
        for part in r.iter_content(65536):f.write(part)
def importar(z,limite=None):
    out.mkdir(exist_ok=True)
    (out/'datos.yaml').write_text(f'path: {out.resolve()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames: [InvalidBrick, Pallete, Brick]\n')
    vistos=set();total=0
    for split in ['test','val','train']:
        prefix='Bricks_Detection_Dataset/OBB/dataset_all/'
        items=[p for p in z.namelist() if p.startswith(prefix+'images/'+split+'/') and p.endswith('.png')][:limite]
        for p in items:
            raw=z.read(p)
            h=hashlib.sha256(raw).digest()
            if h in vistos:continue
            vistos.add(h)
            Image.open(io.BytesIO(raw)).verify()
            lab=p.replace('/images/','/labels/').replace('.png','.txt')
            boxes=[]
            for row in z.read(lab).decode().splitlines():
                if not row.strip():continue
                vals=list(map(float,row.split()))
                assert len(vals)==9 and vals[0] in (0,1,2) and all(-.001<=v<=1.001 for v in vals[1:]),row
                x=vals[1::2];y=vals[2::2]
                boxes.append('%d %f %f %f %f'%(vals[0],(min(x)+max(x))/2,(min(y)+max(y))/2,max(x)-min(x),max(y)-min(y)))
            for key,obj in [(p,raw),(lab,'\n'.join(boxes).encode())]:
                dst=out/key[len(prefix):];dst.parent.mkdir(exist_ok=True,parents=True);dst.write_bytes(obj)
            total+=len(boxes)
        print(split,len(vistos),total,flush=True)
if __name__=='__main__':
    folder.mkdir(exist_ok=True,parents=True)
    path=folder/'bricks.zip'
    if not (folder/'indice').exists():
        (folder/'indice').touch()
        obtener(1002087813,1002342407)
    if path.exists() and path.stat().st_size>=157520997:
        with path.open('rb') as src,(folder/'indice').open('r+b') as dst:
            dst.write(src.read(157520997))
    else:
        obtener(0,157520996)
    importar(zipfile.ZipFile(folder/'indice'))
