"""Propuestas geométricas para cantos de tablas apiladas."""
import cv2
import numpy as np

def zona(gray,box):
    x,y,r,b=box
    a=gray[y:b,x:r]
    if min(a.shape)<40:return None
    ls=cv2.createLineSegmentDetector().detect(a)[0]
    if ls is None:return None
    lines=[]
    for u,v,s,t in ls[:,0]:
        if u>s:u,v,s,t=s,t,u,v
        if s-u>=max(12,.06*a.shape[1]) and abs(t-v)<.19*(s-u):
            lines.append([u,v,s,t])
    if len(lines)<8:return None
    l=np.array(lines)
    mid=(l[:,:2]+l[:,2:])/2
    w=np.median(l[:,2]-l[:,0])
    # Buscar conjuntos de bordes repetidos a diferentes alturas.
    clusters=[]
    for m in mid:
        near=l[(abs(mid[:,0]-m[0])<.52*w)&(abs(mid[:,1]-m[1])<2*w)]
        if len(near)<6 or np.ptp(near[:,1])<w:continue
        clusters.append([np.median(near[:,0]),np.median(near[:,2]),np.percentile(near[:,1],5),np.percentile(near[:,3],95),len(near)])
    if not clusters:return None
    c=np.array(clusters)
    best=c[c[:,4].argmax()]
    group=c[(c[:,2]<best[3])&(c[:,3]>best[2])&(abs(c[:,0]-best[0])<3*w)]
    left,right=group[:,0].min(),group[:,1].max()
    if right-left<1.55*w:return None
    match=l[(mid[:,0]>=left)&(mid[:,0]<=right)&(mid[:,1]>=group[:,2].min()-.65*w)&(mid[:,1]<=group[:,3].max()+.65*w)]
    if len(match)<8:return None
    rect=[max(x,int(x+left-.32*w)),max(y,int(y+match[:,[1,3]].min()-.15*w)),min(r,round(x+right+.35*w)),min(b,round(y+match[:,[1,3]].max()+.3*w))]
    return rect if min(rect[2]-rect[0],rect[3]-rect[1])>=32 else None

def auditar(parts,w,h):
    """Evitar que SAM cuente restos de fondo y caras de una misma pieza."""
    if len(parts)<5:return parts
    stats=[]
    for piece in parts:
        p=np.asarray(piece['p'],np.int32)
        x,y,width,height=cv2.boundingRect(p)
        if width<5:continue
        cols=np.arange(x+width//5,x+width-width//5)
        m=cv2.fillPoly(np.zeros((h,w),'uint8'),[p],1)[:,cols]
        slope=np.polyfit(cols,m.argmax(0),1)[0]
        stats.append((piece,slope,np.median(m.sum(0))))
    if not stats:return []
    angle,thick=np.median([s[1:] for s in stats],axis=0)
    return [dict(p,revision="posible_union" if t>1.45*thick else "pendiente")
            for p,s,t in stats if abs(s-angle)<.30]

def contar(raw,data,box):
    import io,json
    from PIL import Image,ImageOps
    from segment_api import segment
    with Image.open(io.BytesIO(raw)) as src:
        im=np.asarray(ImageOps.exif_transpose(src).convert("L"))
    width,height=data["size"]
    out=dict(version="1.0",foto=data["id"],dimensiones=data["size"],material="Tablas",
             cantidad_confirmada=None,candidatos=None,segmentos=[],estado="SIN_ZONA",zona=None)
    if box is None:
        groups=[item for item in data['items'] if item['clase']=='Tablas' and item['puntaje']>=.30]
        if not groups:return out
        if len(groups)>1:return dict(out,estado="ELEGIR_PILA",opciones=[i['caja'] for i in groups])
        box=groups[0]['caja']
    l,t,r,b=box
    if not 0<=l<r<=width or not 0<=t<b<=height:raise ValueError()
    out['pila']=box
    z=zona(im,box)
    if z is None:return out
    x,y,r,b=z
    if max(r-x,b-y)>6*min(r-x,b-y):return out
    parts=auditar(json.loads(segment(raw,tuple(z),True)),r-x,b-y)
    return dict(out,zona=z,segmentos=parts,candidatos=len(parts) or None,
                estado="PENDIENTE_REVISION" if parts else "SIN_EVIDENCIA")
