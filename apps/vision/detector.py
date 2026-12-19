"""Detección local por vocabulario abierto. Ejecutar desde la raíz del proyecto."""
import os
os.environ.update(HF_HOME=os.path.abspath("modelo/cache"),HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
import argparse
import json
from pathlib import Path
import torch
from transformers import AutoProcessor, AutoModelForZeroShotObjectDetection
from torchvision.ops import batched_nms
from PIL import Image, ImageOps, ImageDraw, ImageFont

CLASES = [
    ("Tablas", "wooden plank", "#087E69"),
    ("Acero", "bundle of steel rebars", "#145DCC"),
    ("Sacos", "cement bag", "#8E38A2"),
    ("Bloques", "concrete block", "#B45D00"),
    ("Ladrillos", "red brick", "#C32B36"),
]

from functools import lru_cache
@lru_cache(1)
def modelo_local():
    torch.set_num_threads(min(4,torch.get_num_threads()))
    proc = AutoProcessor.from_pretrained("modelo",local_files_only=True)
    net = AutoModelForZeroShotObjectDetection.from_pretrained("modelo",local_files_only=True).eval()
    return proc,net

@torch.inference_mode()
def detectar(im, umbral, clases=CLASES, rapido=False):
    proc,net=modelo_local()
    text = "".join(label+" . " for _,label,_ in clases).strip()
    inputs = proc(images=im,text=text,return_tensors="pt",**({"size":{"shortest_edge":384,"longest_edge":672}} if rapido else {}))
    out = net(**inputs)
    # Agrupar los tokens entre puntos para recuperar la clase de cada caja.
    ids = inputs.input_ids[0]
    ends = (ids == proc.tokenizer.convert_tokens_to_ids(".")).nonzero().flatten().tolist()
    assert len(ends)==len(clases)
    scores = torch.stack([out.logits[0,:,a+1:b].amax(1) for a,b in zip([0]+ends,ends)],1).sigmoid()
    conf, cls = scores.max(1)
    xy, wh = out.pred_boxes[0].chunk(2,1)
    boxes = torch.cat([xy-wh/2,xy+wh/2],1).clamp(0,1)*torch.tensor(im.size*2)
    keep = batched_nms(boxes,conf,cls,0.45)
    return [dict(clase=clases[cls[i]][0],puntaje=round(conf[i].item(),3),
                 caja=boxes[i].round().int().tolist()) for i in keep if conf[i]>=umbral]

def dibujar(im, items, base):
    canvas = im.resize((im.width*2,im.height*2))
    d=ImageDraw.Draw(canvas)
    font=ImageFont.load_default(size=19)
    colors={n:c for n,_,c in CLASES}
    for i,item in enumerate(items,1):
        color=colors[item["clase"]]
        x,y,r,b=[2*v for v in item["caja"]]
        d.rectangle((x,y,r,b),outline=color,width=4)
        tag=str(i)
        d.rectangle((x,y,x+36,y+25),fill=color)
        d.text((x+4,y+1),tag,font=font,fill="white")
    result=Image.new("RGB",(canvas.width,canvas.height+64),"#162231")
    result.paste(canvas)
    d=ImageDraw.Draw(result)
    for j,(name,_,color) in enumerate(CLASES):
        x=j*canvas.width//5
        d.rectangle((x,canvas.height,x+canvas.width//5,canvas.height+64),fill=color)
        count=sum(t["clase"]==name for t in items)
        d.text((x+8,canvas.height+17),f"{name}  {count}",font=font,fill="white")
    result.save(base+".png")

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("foto",nargs="?",default="obra-01.jpeg")
    parser.add_argument("--umbral",type=float,default=0.30)
    args=parser.parse_args()
    im=ImageOps.exif_transpose(Image.open(args.foto)).convert("RGB")
    items=detectar(im,args.umbral)
    base="detecciones-"+Path(args.foto).stem
    dibujar(im,items,base)
    Path(base+".json").write_text(json.dumps(dict(estado="PENDIENTE_REVISION",umbral=args.umbral,
        dimensiones=im.size,detecciones=items),indent=2))
    for i,t in enumerate(items,1): print(i,t)
