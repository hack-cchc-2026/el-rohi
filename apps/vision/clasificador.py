from motor import *
import sqlite3
from tokenizers import Tokenizer
from materiales import CLASES
catalog=dict((n,l) for n,l,_ in CLASES)
catalog.update(dict(zip(labels,json.loads(Path('modelo/yolo/config.json').read_text())['id2label'].values())))
catalog.update(json.loads('''{"Andamio":"scaffolding","Alzaprima":"steel shoring props","Carretilla":"wheelbarrow","Escalera":"ladder","Casco":"construction hard hat","Taladro":"electric drill","Pala":"shovel","Cono":"traffic cone","Pallet":"wood pallet","Excavadora":"excavator","Betonera":"concrete mixer","Cable":"coiled cable","Balde":"bucket","Caja":"cardboard box","Bidón":"plastic jerrycan","Perfil":"steel beam","Bandeja":"cable tray","Puerta":"door","Ventana":"window","Extintor":"fire extinguisher","Hormigón":"poured concrete","OSB":"oriented strand board","Terciado":"plywood","Yeso":"plasterboard","Grava":"gravel","Arena":"sand","Aislante":"insulation wool","Cerámica":"ceramic tiles","Pintura":"paint cans","Fondo":"empty wall or floor"}'''))
folder=Path('modelo/referencias')
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-9)
@lru_cache(1)
def text():
    tok=Tokenizer.from_file('modelo/clip/tokenizer.json')
    tok.enable_padding(pad_id=49407)
    ids=np.array([v.ids for v in tok.encode_batch(['a photograph of '+t for t in catalog.values()])],np.int64)
    return norm(session('clip/text_model_quantized').run(None,dict(input_ids=ids))[0])
def encode(images):
    data=np.stack([np.asarray(im.resize((224,224),Image.Resampling.BICUBIC)) for im in images])/255.
    pixels=((data-[.48145466,.4578275,.40821073])/[.26862954,.26130258,.27577711]).astype('float32')
    return norm(session('clip/vision_model_quantized').run(None,dict(pixel_values=pixels.transpose(0,3,1,2)))[0])
def embed(images):
    return np.concatenate([encode(images[i:i+4]) for i in range(0,len(images),4)])
def library():
    path=folder/'texturas.db'
    if not path.exists():return [],None
    with sqlite3.connect(path) as con:rows=con.execute('select id,material from fotos order by id').fetchall()
    if not rows:return [],None
    path=folder/('clip-'+str(len(rows))+'.npy')
    if not path.exists():np.save(path,embed([Image.open(folder/(k+'.jpg')).convert('RGB') for k,_ in rows]))
    return rows,np.load(path)
def verify(d,frames,progress=print):
    crops=[];chosen={}
    for f in frames:
        for t in f['items']:
            idx=t['track']
            if idx not in chosen or t['puntaje']>chosen[idx][0]['puntaje']:chosen[idx]=(t,f)
    if not chosen:return
    for t,f in chosen.values():
        im=Image.open(d/f['file']).convert('RGB')
        crops.append(im.crop(t['caja']))
    progress(f'CLIP · {len(crops)} recortes')
    if not crops:return
    path=d/'vectores.npz'
    ids=list(chosen)
    key=hashlib.sha256(str([(t['caja'],f['file']) for t,f in chosen.values()]).encode()).hexdigest()
    if path.exists() and str(np.load(path)['key'])==key:v=np.load(path)['v']
    else:
        v=embed(crops);np.savez(path,v=v,key=key)
    matches=v@text().T
    rows,refs=library()
    checks={}
    for i,idx in enumerate(ids):
        name=list(catalog)[matches[i].argmax()]
        info={'clip':name}
        if rows:
            k,mat=rows[(refs@v[i]).argmax()]
            info.update(ref=k,superficie=mat)
        checks[idx]=info
    for f in frames:
        for t in f['items']:
            t.update(checks[t['track']])
            t['acuerdo']=t['clip']==t['clase'] and t['puntaje']>=.35
