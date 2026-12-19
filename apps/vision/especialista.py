"""Sugerencias experimentales aisladas del inventario y de los ID de producción."""
from functools import lru_cache
from pathlib import Path
import cv2
@lru_cache(1)
def cargar():
    from piloto import DetectionModel,root,torch
    net=DetectionModel('yolo11n.yaml',nc=3,verbose=False)
    net.load_state_dict(torch.load(root/'piloto.pt',map_location='cpu',weights_only=True))
    return net.eval()
def sugerir(path):
    net=cargar()
    import torch
    from ultralytics.utils.ops import non_max_suppression
    im=cv2.imread(str(path))
    h,w=im.shape[:2];scale=512/max(h,w)
    W,H=max(1,round(w*scale)),max(1,round(h*scale))
    x,y=(512-W)//2,(512-H)//2
    img=cv2.copyMakeBorder(cv2.resize(im,(W,H)),y,512-H-y,x,512-W-x,cv2.BORDER_CONSTANT,value=(114,114,114))
    with torch.no_grad():
        yhat=net(torch.from_numpy(img[:,:,::-1].copy()).permute(2,0,1)[None].float()/255)
        rows=non_max_suppression(yhat,conf_thres=.35,iou_thres=.5)[0]
    items=[]
    for l,t,r,b,p,c in rows.tolist():
        box=[max(0,round((l-x)/scale)),max(0,round((t-y)/scale)),min(w,round((r-x)/scale)),min(h,round((b-y)/scale))]
        if box[2]<=box[0] or box[3]<=box[1]:continue
        items.append(dict(clase=['Bidón','Sacos','Balde'][int(c)],modelo='YOLO11 piloto',puntaje=round(p,3),caja=box,track=len(items)+1,clip='sin contrastar',acuerdo=False))
    return items
if __name__=='__main__':
    from motor import ROOT,json,write
    for p in ROOT.glob('*/result.json'):
        j=json.loads(p.read_text())
        if not j['video']:
            j['piloto']=sugerir(p.parent/'0.jpg')
            print(j['title'],len(j['piloto']))
            write(p,j)
