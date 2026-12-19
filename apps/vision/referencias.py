"""Banco de referencias CC0 de superficies. Descarga explícita y local."""
import json,subprocess,hashlib,sqlite3,time
from pathlib import Path
from PIL import Image
folder=Path('modelo/referencias')
folder.mkdir(exist_ok=True)
def get(url):
    return subprocess.check_output(['curl','--max-time','35','-A','FAENAVision/1.0 (local reference library)','-fsSL',url])
def build():
    index=json.loads(get('https://api.polyhaven.com/assets?t=textures'))
    conn=sqlite3.connect(folder/'texturas.db')
    conn.execute('CREATE TABLE IF NOT EXISTS fotos (id TEXT PRIMARY KEY, material TEXT,url TEXT, licencia TEXT, sha256 TEXT)')
    families={'brick_wall':'Ladrillo','brown_planks':'Tablas','brushed_concrete':'Hormigón','corrugated_iron':'Plancha acanalada','plywood':'Terciado','gravel':'Grava','coast_sand':'Arena','asphalt_':'Asfalto','cobblestone':'Adoquines','patterned_paving':'Pavimento','wood_floor':'Piso de madera','roof_tiles':'Tejas'}
    for pref,cat in families.items():
        for k in [s for s in index if s.startswith(pref)][:4]:
            try:
                file=folder/(k+'.jpg')
                if file.exists():continue
                time.sleep(1.2)
                meta=json.loads(get('https://api.polyhaven.com/files/'+k))
                node=meta['Diffuse']['1k']['jpg']
                raw=get(node['url'])
                if node.get('md5') and hashlib.md5(raw).hexdigest()!=node['md5']:raise ValueError()
                file.write_bytes(raw)
                Image.open(file).verify()
                conn.execute('INSERT OR REPLACE INTO fotos VALUES(?,?,?,?,?)',(k,cat,'https://polyhaven.com/a/'+k,'CC0',hashlib.sha256(raw).hexdigest()))
                conn.commit()
                print(k,flush=True)
            except Exception as e:print(k,str(e)[:80],flush=True)
if __name__=='__main__':build()
