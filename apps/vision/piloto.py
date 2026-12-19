"""Ajuste experimental de YOLO11n. No valida con la misma escena ni sustituye producción."""
import os
from pathlib import Path
os.environ.update(YOLO_CONFIG_DIR=str(Path('.vision').resolve()),MPLCONFIGDIR=str(Path('.vision/mpl').resolve()),YOLO_OFFLINE='true',YOLO_AUTOINSTALL='false')
import torch,cv2,random
from ultralytics import YOLO
from ultralytics.nn.tasks import DetectionModel
from ultralytics.cfg import get_cfg
from ultralytics.utils import yaml_save
torch.set_num_threads(3)
torch.manual_seed(7)
random.seed(7)
root=Path('modelo/datos/bodega')
# Anotaciones visuales provisionales: solo parte visible, no se infieren capas ocultas.
bidones=[(52,792,172,924),(169,770,287,902),(45,899,185,1068),(165,870,311,1026),(66,1011,259,1279),(233,965,407,1227),(463,944,644,1202),(643,920,831,1162),(587,822,746,1005),(579,764,698,856),(510,700,606,776)]
sacos=[(68,616,177,806),(156,539,447,727),(178,705,278,758),(271,646,592,923),(347,849,600,965),(366,915,594,1009),(400,340,640,481),(398,427,640,525),(392,469,633,579),(420,528,634,615),(444,564,637,656),(461,602,635,686),(477,632,636,714),(628,345,814,449),(720,388,960,527),(752,493,959,610),(699,524,960,666),(627,461,960,737),(630,522,960,784),(634,588,949,808),(633,625,941,836),(632,675,927,878),(631,718,898,925)]
def preparar():
    for f in ['images','labels']:(root/f).mkdir(exist_ok=True,parents=True)
    img=next(Path('.vision/jobs').glob('09d0f3023465aab1dcf2873159ac066334ef87521a6be6b6c67111758245b5bf/0.jpg'))
    (root/'images/bodega.jpg').write_bytes(img.read_bytes())
    with (root/'labels/bodega.txt').open('w') as f:
        for i,boxes in enumerate([bidones,sacos,[(856,835,959,1101)]]):
            for l,t,r,b in boxes:print(i,(l+r)/1920,(t+b)/2560,(r-l)/960,(b-t)/1280,file=f)
    yaml_save(root/'datos.yaml',dict(path=str(root.resolve()),train='images',val=None,names=['Bidón','Sacos','Balde']))
def fit():
    preparar()
    model=DetectionModel('yolo11n.yaml',nc=3,verbose=False)
    model.load(YOLO('modelo/yolo/yolo11n.pt').model)
    model.args=get_cfg()
    model.train()
    for layer in model.model[:11]:layer.requires_grad_(False);layer.eval()
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=.001)
    im=cv2.imread(str(root/'images/bodega.jpg'))
    x=torch.tensor([[float(v) for v in l.split()] for l in (root/'labels/bodega.txt').read_text().splitlines()])
    for step in range(36):
        img=cv2.resize(im,(384,512))
        a=random.randint(0,128)
        img=cv2.copyMakeBorder(img,0,0,a,128-a,cv2.BORDER_CONSTANT,value=(114,114,114))
        b=x.clone();b[:,1]=b[:,1]*.75+a/512;b[:,3]*=.75
        if random.random()<.5:img=cv2.flip(img,1);b[:,1]=1-b[:,1]
        inp=torch.from_numpy(img[:,:,::-1].copy()).permute(2,0,1)[None].float()/255
        loss,_=model(dict(img=inp,cls=b[:,:1],bboxes=b[:,1:],batch_idx=torch.zeros(len(b))))
        opt.zero_grad();loss.sum().backward();torch.nn.utils.clip_grad_norm_(model.parameters(),10);opt.step()
        print(step,float(loss.sum()))
    # Recalibrar estadísticas de lote de las capas ajustadas con vistas centradas y desplazadas.
    with torch.no_grad():
        for layer in model.model[11:]:
            for m in layer.modules():
                if isinstance(m,torch.nn.BatchNorm2d):m.reset_running_stats();m.momentum=None
        for a in [64,40,88,56,72,64]:
            img=cv2.copyMakeBorder(cv2.resize(im,(384,512)),0,0,a,128-a,cv2.BORDER_CONSTANT,value=(114,114,114))
            model(torch.from_numpy(img[:,:,::-1].copy()).permute(2,0,1)[None].float()/255)
    torch.save(model.state_dict(),root/'piloto.pt')
if __name__=='__main__':fit()
