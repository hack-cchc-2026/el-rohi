import os
os.environ.update(HF_HOME=os.path.abspath("modelo/cache"),HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
import json
from pathlib import Path
import numpy as np
import cv2
import torch
from transformers import SamModel,SamProcessor
from PIL import Image,ImageOps

@torch.inference_mode()
def masks(im):
    torch.set_num_threads(4)
    proc=SamProcessor.from_pretrained("modelo/sam",local_files_only=True)
    model=SamModel.from_pretrained("modelo/sam",local_files_only=True).eval()
    w,h=im.size
    d=proc(images=im,return_tensors='pt')
    emb=model.get_image_embeddings(d.pixel_values)
    print("Imagen codificada",flush=True)
    pts=torch.tensor([[[(i+.5)*w/8,(j+.5)*h/18]] for j in range(18) for i in range(8)])
    candidates=[]
    for batch in pts.split(8):
        out=model(image_embeddings=emb,input_points=batch[None]*1024/max(w,h))
        for a,s in zip(out.pred_masks[0].flatten(0,1),out.iou_scores.flatten()):
            if s<.55:continue
            k=256/max(w,h)
            m=cv2.resize(a.numpy()[:round(h*k),:round(w*k)],(w,h))>0
            if not .002<m.mean()<.25:continue
            candidates.append((float(s),m))
    return candidates

def select(candidates,tablas=False):
    keep=[]
    for s,m in sorted(candidates,key=lambda t:-t[0]):
        if s<.70:continue
        c=max(cv2.findContours(m.astype("uint8"),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],key=cv2.contourArea)
        if cv2.contourArea(c)<3:continue
        m=cv2.drawContours(np.zeros(m.shape,"uint8"),[c],0,1,-1)>0
        if tablas:
            _,(w,h),angle=cv2.minAreaRect(c)
            if m[:2].any() or m[-2:].any():continue
            if w > .55*m.shape[1] or h > .55*m.shape[1] or min(w,h)<1 or not 1.9<max(w,h)/min(w,h)<6:continue
            if abs(angle if w>h else angle-90)>20 or m.mean()<.008:continue
            if cv2.contourArea(c)/(w*h)<.60:continue
        if any((m&n).sum()>.55*min(m.sum(),n.sum()) for _,n in keep):continue
        keep.append((s,m))
    return sorted(keep,key=lambda t:np.where(t[1])[0].mean())

def polygons(keep):
    result=[]
    for s,m in keep:
        c=max(cv2.findContours(m.astype('uint8'),cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0],key=cv2.contourArea)
        result.append(dict(score=round(s,3),p=cv2.approxPolyDP(c,.65,True).reshape(-1,2).tolist()))
    return result
if __name__=='__main__':
    import sys
    im=ImageOps.exif_transpose(Image.open(sys.argv[1])).convert('RGB').crop(tuple(map(int,sys.argv[2:6])))
    cand=masks(im)
    np.savez_compressed('.vision/test',s=[i for i,_ in cand],m=[m for _,m in cand])
    print(len(cand),len(select(cand)))
