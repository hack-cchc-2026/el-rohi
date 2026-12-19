from motor import *
from clasificador import verify
def iou(a,b):
    l,t,r,k=a;x,y,w,h=b
    o=max(0,min(r,w)-max(l,x))*max(0,min(k,h)-max(t,y))
    return o/max(1,(r-l)*(k-t)+(w-x)*(h-y)-o)
def track(frames):
    last={};serial=0
    for i,f in enumerate(frames):
        used=set();items=[]
        for t in sorted(f['items'],key=lambda a:-a['puntaje']):
            a=t['caja']
            if min(a[2]-a[0],a[3]-a[1])<9:continue
            dupe=next((m for m in items if iou(a,m['caja'])>.57),None)
            if dupe:
                if dupe['clase']==t['clase'] and t['modelo']!=dupe['modelo']:dupe['modelo']='YOLO + DINO'
                continue
            best,idx=max(((iou(a,b),j) for j,(n,b,c) in last.items() if i-n<=3 and j not in used and c==t['clase']),default=(0,0))
            if best<.22:
                serial+=1;idx=serial
            used.add(idx);last[idx]=(i,a,t['clase']);t['track']=idx;items.append(t)
        f['items']=items
def process(src,video=True,title=None,prior=None,progress=print):
    k=digest(src);d=ROOT/k
    frames=extract(src,d,video,progress)
    keyframes(d,frames,progress)
    track(frames)
    gasto=verify(d,frames,progress)
    result=dict(id=k,title=title or src.name,video=video,frames=frames,previo=prior or [],fecha=time.time(),
                gasto_bedrock_usd=gasto or 0)
    if not video and Path('modelo/datos/bodega/piloto.pt').is_file():
        try:
            from especialista import sugerir
            result['piloto']=sugerir(d/'0.jpg')
        except Exception:
            import traceback
            traceback.print_exc()
    write(d/'result.json',result)
    return result
def previous(paths):
    old=[]
    for p in paths:
        f=p.parent/'inventario.json'
        if f.exists():
            j=json.loads(f.read_text())
            for z,row in j['salas'].items():
                old.extend(dict(zona=z,tipo=o.get('tipo'),cantidad=o.get('cantidad'),motor=j['motor']) for o in row.get('objetos',[]))
    return old
if __name__=='__main__':
    for k,paths in sources().items():
        frames=json.loads((ROOT/k/'frames.json').read_text())
        while len(list((ROOT/k).glob('dino*.json')))<math.ceil(len(frames)/16):time.sleep(2)
        out=process(paths[0],True,'Recorrido · '+paths[0].parent.name,previous(paths))
        print(out['title'],len(out['frames']),flush=True)
