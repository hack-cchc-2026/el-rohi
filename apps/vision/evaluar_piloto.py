from piloto import *
from ultralytics.utils.ops import non_max_suppression
from collections import Counter
model=DetectionModel('yolo11n.yaml',nc=3,verbose=False)
model.load_state_dict(torch.load(root/'piloto.pt',map_location='cpu',weights_only=True))
model.eval()
im=cv2.imread(str(root/'images/bodega.jpg'))
img=cv2.copyMakeBorder(cv2.resize(im,(384,512)),0,0,64,64,cv2.BORDER_CONSTANT,value=(114,114,114))
with torch.no_grad():
    y=model(torch.from_numpy(img[:,:,::-1].copy()).permute(2,0,1)[None].float()/255)
    rows=non_max_suppression(y,conf_thres=.35,iou_thres=.5)[0]
    print(Counter(int(t[-1])for t in rows))
    for l,t,r,b,p,c in rows.tolist():
        a=int((l-64)*2.5);v=int(t*2.5)
        color=[(225,120,10),(45,180,30),(0,150,240)][int(c)]
        cv2.rectangle(im,(a,v),(int((r-64)*2.5),int(b*2.5)),color,2)
        cv2.putText(im,['Bidon','Saco','Balde'][int(c)],(a,v+15),0,.5,color,2)
cv2.putText(im,'PILOTO - MISMA FOTO DE ENTRENAMIENTO',(18,40),0,1,(0,0,0),2)
cv2.imwrite('informes/piloto.jpg',im)
