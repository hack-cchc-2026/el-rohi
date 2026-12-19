import os
os.environ.update(OMP_NUM_THREADS='3',TOKENIZERS_PARALLELISM='false')
import json,cv2,hashlib,math,time,io
import numpy as np
from pathlib import Path
import onnxruntime as ort
from functools import lru_cache
from PIL import Image,ImageOps
cv2.setNumThreads(2)
ROOT=Path('.vision/jobs')
ROOT.mkdir(parents=True,exist_ok=True)
def digest(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def write(path,obj):
    tmp=path.with_suffix('.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False))
    tmp.replace(path)
@lru_cache(None)
def session(path):
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=3
    return ort.InferenceSession('modelo/'+path+'.onnx',opts,providers=['CPUExecutionProvider'])
labels='Persona|Bicicleta|Auto|Moto|Avión|Bus|Tren|Camión|Bote|Semáforo|Grifo|Señal|Parquímetro|Banco|Ave|Gato|Perro|Caballo|Oveja|Vaca|Elefante|Oso|Cebra|Jirafa|Mochila|Paraguas|Bolso|Corbata|Maleta|Disco|Esquís|Tabla de nieve|Pelota|Cometa|Bate|Guante|Patineta|Tabla de surf|Raqueta|Botella|Copa|Taza|Tenedor|Cuchillo|Cuchara|Tazón|Plátano|Manzana|Sándwich|Naranja|Brócoli|Zanahoria|Hot dog|Pizza|Dona|Torta|Silla|Sofá|Maceta|Cama|Mesa|Inodoro|Pantalla|Notebook|Mouse|Control remoto|Teclado|Celular|Microondas|Horno|Tostador|Lavamanos|Refrigerador|Libro|Reloj|Florero|Tijeras|Peluche|Secador|Cepillo'.split('|')
# YOLO viene entrenado en COCO (maletas, animales, comida…): en obra solo sirven estas clases. El resto ensuciaba el
# inventario (sacos marcados como "Maleta").
YOLO_UTILES={'Persona','Bicicleta','Auto','Moto','Camión','Bus','Silla','Mesa'}
def yolo(im):
    h,w=im.shape[:2]; k=640/max(h,w); W,H=round(w*k),round(h*k)
    x,y=(640-W)//2,(640-H)//2
    a=np.full((640,640,3),114,np.uint8)
    a[y:y+H,x:x+W]=cv2.resize(im,(W,H))
    out=session('yolo/model').run(None,{'images':a[:,:,::-1].transpose(2,0,1)[None].astype('float32')/255})[0][0]
    items=[]
    for *p,s,c in out:
        if s<.32:continue
        box=np.clip((np.array(p)-[x,y,x,y])/k,0,[w,h,w,h]).round().astype(int).tolist()
        if labels[int(c)] in YOLO_UTILES and min(box[2]-box[0],box[3]-box[1])>=9:items.append(dict(clase=labels[int(c)],puntaje=round(float(s),3),caja=box,modelo='YOLO'))
    return items

def extract(src,d,video=True,progress=print):
    d.mkdir(exist_ok=True)
    if (d/'frames.json').exists():return json.loads((d/'frames.json').read_text())
    frames=[]
    def add(im,t):
        h,w=im.shape[:2]
        if max(w,h)>1440:im=cv2.resize(im,None,fx=1440/max(w,h),fy=1440/max(w,h))
        file=str(len(frames))+'.jpg'
        if not cv2.imwrite(str(d/file),im,[cv2.IMWRITE_JPEG_QUALITY,93]):raise IOError()
        frames.append(dict(t=round(t,2),file=file,items=yolo(im),size=list(im.shape[1::-1])))
    if video:
        cap=cv2.VideoCapture(str(src),cv2.CAP_FFMPEG)
        fps=cap.get(5);n=int(cap.get(7))
        if not cap.isOpened() or not 0<fps<=300 or n<1:raise ValueError('Video ilegible')
        step=max(1,round(fps/2),math.ceil(n/600))
        i=0
        try:
            while cap.grab():
                if i%step==0 or i==n-1:
                    ok,im=cap.retrieve()
                    if ok:add(im,i/fps)
                    if len(frames)%10==0:progress(f'Video · {int(100*i/n)}%')
                i+=1
                if i>n+fps*5:raise ValueError('Duración inconsistente')
        finally:cap.release()
        if i<n*.98:raise ValueError('Video incompleto')
    else:
        from pillow_heif import register_heif_opener
        register_heif_opener()
        with Image.open(src,formats=['JPEG','PNG','WEBP','HEIF']) as pic:
            if pic.width*pic.height>32000000:raise ValueError('Máximo 32 MP')
            add(cv2.cvtColor(np.asarray(ImageOps.exif_transpose(pic).convert('RGB')),cv2.COLOR_RGB2BGR),0)
    if not frames:raise ValueError('Sin imágenes')
    write(d/'frames.json',frames)
    return frames

def sources():
    seen={}
    for p in sorted(Path(os.environ.get('FAENA_INVENTARIOS_DIR','../plataforma/datos/inventarios')).glob('INV-*/video.*')):
        if p.suffix.lower() not in (".mov",".mp4",".m4v",".avi",".mkv",".webm") or p.is_symlink() or p.parent.is_symlink():continue
        k=digest(p)
        seen.setdefault(k,[]).append(p)
    return seen

def keyframes(d,frames,progress=print):
    from detector import detectar
    from identificacion import clases_dino,fusionar
    classes=clases_dino()          # solo materiales de obra, en inglés, con sinónimos por clase
    rapido=len(frames)>1           # una foto se analiza a resolución completa
    for f in frames:               # frames.json de análisis antiguos puede traer clases COCO que no sirven en obra
        f['items']=[t for t in f['items'] if t.get('modelo')!='YOLO' or t['clase'] in YOLO_UTILES]
    # Fotograma más nítido en cada intervalo, hasta 12 intervalos.
    for group in np.array_split(np.arange(len(frames)),min(12,math.ceil(len(frames)/16))):
        def quality(i):
            gray=cv2.imread(str(d/frames[i]['file']),0)
            return cv2.Laplacian(gray,cv2.CV_32F).var()
        i=int(max(group,key=quality))
        path=d/f'dino-corinto-{i}.json'
        if not path.exists():
            progress(f'Grounding DINO · segundo {frames[i]["t"]}')
            im=Image.open(d/frames[i]['file']).convert('RGB')
            det=fusionar(detectar(im,.20,classes,rapido))
            write(path,[dict(t,modelo='DINO') for t in det[:35]])
        frames[i]['clave']=True
        frames[i]['items']+=json.loads(path.read_text())
if __name__=='__main__':
    for k in sources():
        d=ROOT/k
        while not (d/'frames.json').exists():time.sleep(1)
        keyframes(d,json.loads((d/'frames.json').read_text()))
