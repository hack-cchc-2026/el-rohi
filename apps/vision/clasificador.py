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
def textos_vocab():
    """Un vector de texto por clase del vocabulario (promedio de sus frases) y uno para el fondo."""
    from identificacion import VOCAB,FONDO
    grupos=[(n,frases) for n,_,_,frases,_ in VOCAB]+[FONDO]
    tok=Tokenizer.from_file('modelo/clip/tokenizer.json')
    tok.enable_padding(pad_id=49407)
    vecs=[]
    for _,frases in grupos:
        ids=np.array([v.ids for v in tok.encode_batch(['a photograph of '+t for t in frases])],np.int64)
        vecs.append(norm(norm(session('clip/text_model_quantized').run(None,dict(input_ids=ids))[0]).mean(0)))
    return [n for n,_ in grupos],np.stack(vecs)
_vocab=None
def vocab():
    global _vocab
    if _vocab is None:_vocab=textos_vocab()
    return _vocab
def verify(d,frames,progress=print):
    import identificacion as ID
    crops=[];chosen={}
    for f in frames:
        for t in f['items']:
            idx=t['track']
            if idx not in chosen or t['puntaje']>chosen[idx][0]['puntaje']:chosen[idx]=(t,f)
    if not chosen:return
    images={}
    for t,f in chosen.values():
        im=images.setdefault(f['file'],Image.open(d/f['file']).convert('RGB'))
        crops.append(im.crop(t['caja']))
    progress(f'CLIP · {len(crops)} recortes')
    path=d/'vectores.npz'
    ids=list(chosen)
    key=hashlib.sha256(str([(t['caja'],f['file']) for t,f in chosen.values()]).encode()).hexdigest()
    if path.exists() and str(np.load(path)['key'])==key:v=np.load(path)['v']
    else:
        v=embed(crops);np.savez(path,v=v,key=key)
    nombres,tv=vocab()
    sims=v@tv.T
    probs=np.exp(100*(sims-sims.max(1,keepdims=True)));probs/=probs.sum(1,keepdims=True)
    from corinto import referencias
    ejemplos=referencias()[:64]
    if ejemplos:
        banco=embed([Image.open(p).convert('RGB') for _,_,p in ejemplos])
    rows,refs=library()
    usar_ia=ID.bedrock_disponible()
    cache=d/'identificacion-v2.json'
    previo=json.loads(cache.read_text()) if cache.exists() else {}
    checks={};gasto=0.0
    for i,idx in enumerate(ids):
        t,f=chosen[idx]
        orden=probs[i].argsort()[::-1][:3]
        top3=[[nombres[j],round(float(probs[i][j]),3)] for j in orden]
        info={'clip':top3[0][0],'clip_top3':top3,'dino':t['clase']}
        if ejemplos:
            scores=banco@v[i]
            j=int(scores.argmax())
            info.update(studio=ejemplos[j][0]+' · '+ejemplos[j][1],similitud=round(float(scores[j]),3))
        if rows:
            k,mat=rows[(refs@v[i]).argmax()]
            info.update(ref=k,superficie=mat)
        clave=f"{f['file']}:{t['caja']}"
        if t['clase'] not in ID.NOMBRES:      # YOLO (persona, vehículo, mueble): no pasa por el vocabulario de obra
            info.update(clase=t['clase'],estado_id='confirmado' if t['puntaje']>=.5 else 'revisar')
        else:
            arb=None
            necesita=not(info['clip']==t['clase'] and t['puntaje']>=ID.UMBRAL.get(t['clase'],.3))
            if necesita and usar_ia:
                if clave in previo and 'arbitro' in previo[clave]:arb=previo[clave]['arbitro']
                else:
                    progress(f'Nova Pro · árbitro #{idx}')
                    try:
                        arb,conf,usd=ID.arbitrar(images[f['file']],t['caja'],d.name);gasto+=usd
                    except Exception as e:
                        arb=None;info['arbitro_error']=str(e)[:120]
                info['arbitro']=arb
            clase,estado=ID.decidir(t['clase'],t['puntaje'],info['clip'],arb)
            info.update(clase=clase,estado_id=estado)
            if estado!='revisar' and usar_ia:
                if clave in previo and 'unidades' in previo[clave]:info['unidades']=previo[clave]['unidades']
                else:
                    progress(f'Nova Pro · unidades #{idx}')
                    try:
                        info['unidades'],usd=ID.estimar_unidades(images[f['file']],t['caja'],clase,d.name);gasto+=usd
                    except Exception as e:
                        info['unidades']=None;info['unidades_error']=str(e)[:120]
        info['acuerdo']=info['estado_id']!='revisar'
        checks[idx]=info
        # Solo se guarda lo que Bedrock respondió de verdad: un error se reintenta en el próximo análisis.
        previo[clave]={k:info[k] for k in ('arbitro','unidades') if k in info and k+'_error' not in info}
    write(cache,previo)
    for f in frames:
        for t in f['items']:
            t.update(checks[t['track']])
    return round(gasto,5)
